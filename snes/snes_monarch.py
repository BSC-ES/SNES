import sys
import os
import gc
import timeit
import numpy as np
from warnings import warn
from copy import deepcopy
from datetime import timedelta
from snes.config import parse_path, add_months, ConfigMonarch
from snes import Snes, DATE_PATTERNS
from nes import open_netcdf
from mpi4py import MPI
import traceback


class SnesMonarch(Snes):
    """
    Attributes
    ----------

    """

    def __init__(self, config):
        """
        Initialize the SNES class for MONARCH original file

        Parameters
        ----------
        config : Config
            Configuration object
        """
        self.fill_first_hour_from = config.arguments.fill_first_hour_from
        self.fill_first_hour_days_backward = config.arguments.fill_first_hour_days_backward

        super(SnesMonarch, self).__init__(config)

    def check_configuration(self, csv_info, errors_list=None, warnings_list=None):
        if errors_list is None:
            errors_list = []
        if warnings_list is None:
            warnings_list = []

        # Fill First hour checks
        if self.fill_first_hour_from is not None:
            if self.nes_method == "T":
                errors_list.append("To Fill First Hour 'nes_method' cannot be 'T'")
        if self.fill_first_hour_from == "original_file":
            if self.start_date is None:
                errors_list.append("To Fill First Hour from original file, 'start_date' argument must be set")
            if not any(date_format in self.original_file for date_format in DATE_PATTERNS):
                errors_list.append(
                    "To Fill First Hour from original file, 'original_file' argument must contain any "
                    + f"date pattern as {DATE_PATTERNS}"
                )
        elif self.fill_first_hour_from == "reduced_path":
            if self.reduced_path is None:
                errors_list.append("To Fill First Hour from reduced file 'reduced_path' argument must be set")
        elif self.fill_first_hour_from == "final_path":
            if self.final_path is None:
                errors_list.append("To Fill First Hour from final file 'final_path' argument must be set")
            if self.final_format != "netcdf":
                errors_list.append("To Fill First Hour from final file 'final_format' must be 'netcdf'")

        return super(SnesMonarch, self).check_configuration(csv_info, errors_list, warnings_list)

    def read_original_file(self, comm=None, variables=None, date=None):
        """

        Parameters
        ----------
        comm : MPI.Communicator, None
            Communicator to use to read the original file
        variables : list, str, None
            List of variables to read. If it is not set will use the calculated needed ones.
        date : datetime, None
            Datetime of the path to read

        Returns
        -------
        Nes
            A Nes original file
        """
        if comm is None:
            comm = self.comm
        file_path = parse_path(self.original_file, date=date)
        orig_ds = open_netcdf(
            path=file_path,
            comm=comm,
            parallel_method=self.nes_method,
            avoid_first_hours=self.avoid_first_hours,
            avoid_last_hours=self.avoid_last_hours,
            first_level=self.first_level,
            last_level=self.last_level,
            balanced=True,
        )

        # MONARCH original files has the surface at the top vertical layer
        orig_ds.set_level_direction("down")

        if variables is None:
            orig_ds.keep_vars(self.needed_vars)
        else:
            orig_ds.keep_vars(variables)
        return orig_ds

    # noinspection DuplicatedCode
    def do_formatting(self, orig_ds, row, var_step, time_res_orig):
        # Updating needed_vars list to free the non-used one as soon as possible
        st_time = timeit.default_timer()
        if self.master:
            print(f"\tReading for '{row['var_name']}' variable", flush=True)
        self.needed_vars = self.get_needed_vars(self.csv_info.loc[var_step + 1:, "var_list"].tolist())

        # Loading
        orig_ds.load(row["var_list"])
        self.apply_data_type(orig_ds)
        self.reading_time += timeit.default_timer() - st_time

        # FillFirstHour from Original File
        if self.fill_first_hour_from == "original_file":
            if self.nes_method != "T":
                # Find previous day original file
                first_hour_path = None
                for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                    first_hour_path = parse_path(
                        self.original_file,
                        date=orig_ds.time[0] - timedelta(hours=(24 * day_delay) + self.avoid_first_hours))
                    if os.path.exists(first_hour_path):
                        break
                    else:
                        first_hour_path = None
                if first_hour_path is not None:
                    orig_ds = self.fill_first_hour_no_t(first_hour_path, orig_ds, row["var_list"])
                else:
                    warn("FILL FIRST HOUR NO FILLED. Files not found")
        # Calculating
        if self.master:
            print(f"\tCalculating '{row['var_name']}' variable", flush=True)
        st_time = timeit.default_timer()
        var_ds, time_res = self.get_variable_data(orig_ds, row, time_res_orig)
        self.apply_data_type(var_ds)

        self.calc_time += timeit.default_timer() - st_time

        # FillFirstHour from reduced
        if self.fill_first_hour_from == "reduced_path":
            if self.nes_method != "T":
                # Find previous day reduced
                first_hour_path = None
                for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                    first_hour_path = parse_path(
                        self.reduced_path,
                        date=var_ds.time[0] - timedelta(hours=24 * day_delay),
                        time_resolution=time_res,
                        var_name=row["var_name"],
                    )
                    if os.path.exists(first_hour_path):
                        break
                    else:
                        first_hour_path = None
                if first_hour_path is not None:
                    var_ds = self.fill_first_hour_no_t(first_hour_path, var_ds, [row["var_name"]])
                else:
                    warn("FILL FIRST HOUR NO FILLED. Files not found")

        # Trying to clean memory
        if var_step + 1 >= len(self.csv_info):
            del orig_ds
            gc.collect()

        # Writing
        if self.reduced_path is not None and row["reduced_path"]:
            st_time = timeit.default_timer()
            self.write_netcdf_data(var_ds, self.reduced_path, time_res)
            self.writing_time += timeit.default_timer() - st_time
        return var_ds, time_res

    def do_vertical_interp(self, var_ds, row, time_res, vertical_component, date_aux=None, info=True):
        if vertical_component is None:
            st_time = timeit.default_timer()
            vertical_component = self.read_original_file(
                comm=self.comm, variables=self.vertical_coordinate, date=date_aux)
            vertical_component.load()
            if self.nes_method != "T" and self.fill_first_hour_from == "original_file":
                # Find previous day original file
                first_hour_path = None
                for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                    first_hour_path = parse_path(
                        self.original_file,
                        date=vertical_component.time[0] - timedelta(hours=(24 * day_delay) + self.avoid_first_hours))
                    if os.path.exists(first_hour_path):
                        break
                    else:
                        first_hour_path = None
                if first_hour_path is not None:
                    vertical_component = self.fill_first_hour_no_t(
                        first_hour_path, vertical_component, [self.vertical_coordinate])
                else:
                    warn("FILL FIRST HOUR NO FILLED. Files not found")

            self.reading_time += timeit.default_timer() - st_time

        return super(SnesMonarch, self).do_vertical_interp(var_ds, row, time_res, vertical_component, date_aux, info)

    def fill_first_hour_no_t(self, orig_path, dst_nessy, var_list):
        if self.master:
            print(f"Replacing values for time step {dst_nessy.time[0]} and variables {var_list} with data "
                  f"from {orig_path} file.", flush=True)
        first_hour_ds = open_netcdf(
            path=orig_path,
            comm=self.comm,
            parallel_method=self.nes_method,
            balanced=True,
        )
        first_hour_ds.keep_vars(var_list)
        # Select only the needed date
        first_hour_ds.sel(
            time_min=dst_nessy.time[0],
            time_max=dst_nessy.time[0],
            lev_min=self.first_level,
            lev_max=self.last_level,
        )
        first_hour_ds.load()
        self.apply_data_type(first_hour_ds)
        for var_name in var_list:
            dst_nessy.variables[var_name]["data"][0, :] = first_hour_ds.variables[var_name]["data"][0, :]
        return dst_nessy

    def main(self):
        """
        Main function
        """
        aux_date = deepcopy(self.start_date)

        while aux_date <= self.end_date:
            if self.master_world:
                if self.start_date != self.end_date:
                    print(f"Processing {aux_date}", flush=True)
            st_time = timeit.default_timer()
            self.needed_vars = self.get_needed_vars(self.csv_info["var_list"])
            orig_ds = self.read_original_file(date=aux_date, comm=self.comm)

            time_res_orig = self.get_time_resolution(orig_ds.get_full_times())
            vertical_component = None
            self.reading_time += timeit.default_timer() - st_time

            for i, (i_row, row) in enumerate(self.csv_info.iterrows()):
                if self.master:
                    if len(self.csv_info) > 1:
                        print(f"'{row['var_name']}' variable ({i + 1}/{len(self.csv_info)})", flush=True)
                    else:
                        print(f"'{row['var_name']}' variable", flush=True)

                # ===== Formatting =====
                # with FileLock(parse_path(self.original_file, date=aux_date) + '.{0}.lock'.format(self.rank)):
                var_ds, time_res = self.do_formatting(orig_ds, row, i, time_res_orig)

                horiz_interp_done = False
                for step in self.order:
                    if step == "daily_stats":
                        if row["daily_stats"].strip() not in [None, "", np.nan]:
                            var_ds, time_res = self.do_daily_stats(var_ds, row)
                    elif step == "vert_interp":
                        if row["vert_interp"] is True:
                            var_ds = self.do_vertical_interp(
                                var_ds,
                                row,
                                time_res,
                                vertical_component,
                                date_aux=aux_date,
                            )
                    elif step == "horiz_interp":
                        if row["horiz_interp"] is True:
                            var_ds = self.do_horiz_interp(
                                var_ds,
                                time_res,
                                write=row["horiz_interpolated_path"],
                                flux=row["flux"],
                                units=row["units"],
                            )
                            if row["vert_interp"] is True:
                                # Interpolating vertical coordinate
                                st_time = timeit.default_timer()
                                vertical_component = self.read_original_file(
                                    comm=self.comm,
                                    variables=self.vertical_coordinate,
                                    date=aux_date,
                                )
                                vertical_component.load()
                                if (self.nes_method != "T" and self.fill_first_hour_from == "original_file"):
                                    # Find previous day original file
                                    first_hour_path = None
                                    for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                                        first_hour_path = parse_path(
                                            self.original_file,
                                            date=aux_date - timedelta(hours=(24 * day_delay) + self.avoid_first_hours),
                                        )
                                        if os.path.exists(first_hour_path):
                                            break
                                        else:
                                            first_hour_path = None
                                    if first_hour_path is not None:
                                        vertical_component = self.fill_first_hour_no_t(
                                            first_hour_path,
                                            vertical_component,
                                            [self.vertical_coordinate],
                                        )
                                    else:
                                        warn("FILL FIRST HOUR NO FILLED. Files not found")
                                # self.apply_data_type(vertical_component)
                                self.reading_time += timeit.default_timer() - st_time
                                vertical_component = self.do_horiz_interp(
                                    vertical_component,
                                    write=False,
                                    info=False,
                                    flux=row["flux"],
                                    units=row["units"],
                                )
                    elif step == "sum_levels":
                        if row["sum_levels"] is True:
                            var_ds = self.do_sum_levels(var_ds, row, time_res)

                # Final output.
                if self.final_path is not None and row["final_path"]:
                    st_time = timeit.default_timer()
                    if self.final_format in ["netcdf", "CAMS_RA"]:
                        # FillFirstHour from reduced
                        if self.fill_first_hour_from == "final_path":
                            if self.nes_method != "T":
                                # Find previous day reduced
                                first_hour_path = None
                                for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                                    first_hour_path = parse_path(
                                        self.final_path,
                                        date=var_ds.time[0]
                                        - timedelta(hours=24 * day_delay),
                                        time_resolution=time_res,
                                        var_name=row["var_name"],
                                    )
                                    if os.path.exists(first_hour_path):
                                        break
                                    else:
                                        first_hour_path = None
                                if first_hour_path is not None:
                                    var_ds = self.fill_first_hour_no_t(first_hour_path, var_ds, [row["var_name"]])
                                else:
                                    warn("FILL FIRST HOUR NO FILLED. Files not found")
                        elif self.fill_first_hour_from is not None and self.fill_first_hour_from.startswith("/"):
                            if self.nes_method != "T":
                                # Find previous day reduced
                                first_hour_path = None
                                for day_delay in range(1, self.fill_first_hour_days_backward + 1):
                                    first_hour_path = parse_path(
                                        self.fill_first_hour_from,
                                        date=var_ds.time[0]
                                        - timedelta(hours=24 * day_delay),
                                        time_resolution=time_res,
                                        var_name=row["var_name"],
                                    )
                                    if os.path.exists(first_hour_path):
                                        break
                                    else:
                                        first_hour_path = None
                                if first_hour_path is not None:
                                    var_ds = self.fill_first_hour_no_t(
                                        first_hour_path, var_ds, [row["var_name"]]
                                    )
                                else:
                                    warn("FILL FIRST HOUR NO FILLED. Files not found")
                        self.write_netcdf_data(var_ds, self.final_path, time_res, nc_type=self.final_format)
                    elif self.final_format == "grib2":
                        # Remove data from pollen if needed
                        var_ds = self.grib2_month_constraint(var_ds, row, st_month=row["start_month"],
                                                             end_month=row["end_month"])
                        variable_keys = {}
                        for att_name, att_value in row.items():
                            if str(att_name).startswith("grib2:"):
                                variable_keys[att_name[6:]] = str(att_value)
                        self.write_grib2_data(var_ds, self.final_path, time_res, variable_keys)
                    else:
                        raise NotImplementedError(f"Final format {self.final_format} not implemented")
                    self.writing_time += timeit.default_timer() - st_time

                # Clean and free mem
                del var_ds
                gc.collect()

            if self.chunk_size in ["day", "daily"]:
                aux_date += timedelta(days=1)
            elif self.chunk_size in ["month", "monthly"]:
                aux_date = add_months(aux_date, months=1)
            elif self.chunk_size in ["year", "yearly"]:
                aux_date = aux_date.replace(year=aux_date.year + 1)
            else:
                break

        self.print_times()
        return None


def run(config_path=None):
    """
    Run
    """
    try:
        SnesMonarch(ConfigMonarch(conf_path=config_path)).main()

    except Exception as e:
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Critical error detected {e}, aborting MPI.",)
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Traceback:\n{traceback.format_exc()}")
        sys.stderr.write(f"Traceback:\n{traceback.format_exc()}")

        sys.stdout.flush()
        sys.stderr.flush()

        MPI.COMM_WORLD.Abort(1)


if __name__ == "__main__":
    run()
