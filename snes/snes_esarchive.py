import sys
import gc
import timeit
import numpy as np
from copy import deepcopy
from datetime import timedelta
from snes import Snes
from snes.config import parse_path, add_months, ConfigEsarchive
from nes import concatenate_netcdfs, Nes
from mpi4py import MPI
import traceback


class SnesEsarchive(Snes):
    """
    Attributes
    ----------

    """

    def __init__(self, config):
        """
        Initialize the SNES class

        Parameters
        ----------
        config : Config
            Configuration object
        """
        super(SnesEsarchive, self).__init__(config)

    def read_original_file(self, orig_ds=None, variables=None, date=None):
        """

        Parameters
        ----------
        orig_ds : Nes, None
            Nes where concatenate data
        variables : list, str
            List of variables to read. If it is not set will use the calculated needed ones.
        date : datetime, None
            Datetime of the path to read

        Returns
        -------
        Nes
            A Nes original file
        """
        if isinstance(variables, str):
            variables = [variables]
        file_list = []
        if orig_ds is not None:
            file_list.append(orig_ds)
        for var_name in variables:
            if isinstance(orig_ds, Nes):
                if var_name not in orig_ds.variables.keys():
                    file_list.append(parse_path(self.original_file, date=date, var_name=var_name))
            else:
                file_list.append(parse_path(self.original_file, date=date, var_name=var_name))
        orig_ds = concatenate_netcdfs(
            file_list,
            comm=self.comm,
            parallel_method=self.nes_method,
            avoid_first_hours=self.avoid_first_hours,
            avoid_last_hours=self.avoid_last_hours,
            first_level=self.first_level,
            last_level=self.last_level,
            balanced=True,
        )

        orig_ds.keep_vars(self.needed_vars + variables)

        return orig_ds

    def do_formatting(self, orig_ds, row, var_step, time_res_orig):
        self.needed_vars = self.get_needed_vars(self.csv_info.loc[var_step + 1:, "var_list"].tolist())

        orig_ds.load()
        self.apply_data_type(orig_ds)

        return orig_ds, time_res_orig

    def do_vertical_interp(self, var_ds, row, time_res, vertical_component, date=None, info=True):
        if vertical_component is None:
            st_time = timeit.default_timer()
            vertical_component = self.read_original_file(variables=self.vertical_coordinate, date=date)
            vertical_component.load()
            self.reading_time += timeit.default_timer() - st_time

        return super(SnesEsarchive, self).do_vertical_interp(var_ds, row, time_res, vertical_component, date, info)

    def main(self):
        """
        Main function
        """
        aux_date = deepcopy(self.start_date)

        while aux_date <= self.end_date:
            for i, (i_row, row) in enumerate(self.csv_info.iterrows()):
                orig_ds = None
                st_time = timeit.default_timer()
                self.needed_vars = self.get_needed_vars(self.csv_info["var_list"])
                orig_ds = self.read_original_file(orig_ds=orig_ds, date=aux_date, variables=row["var_list"])

                time_res_orig = self.get_time_resolution(orig_ds.get_full_times())
                vertical_component = None
                self.reading_time += timeit.default_timer() - st_time
                if self.master:
                    if len(self.csv_info) > 1:
                        print(f"'{row['var_name']}' variable ({i + 1}/{len(self.csv_info)})", flush=True)
                    else:
                        print(f"'{row['var_name']}' variable", flush=True)

                # ===== Formatting =====
                var_ds, time_res = self.do_formatting(orig_ds, row, i, time_res_orig)
                for step in self.order:
                    if step == "daily_stats":
                        if row["daily_stats"].strip() not in [None, "", np.nan]:
                            var_ds, time_res = self.do_daily_stats(var_ds, row)
                    elif step == "vert_interp":
                        if row["vert_interp"] is True:
                            var_ds = self.do_vertical_interp(var_ds, row, time_res, vertical_component, date=aux_date)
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
                                    orig_ds=None,
                                    variables=[self.vertical_coordinate],
                                    date=aux_date,
                                )
                                vertical_component.load()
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
                        self.write_netcdf_data(var_ds, self.final_path, time_res, nc_type=self.final_format)
                    elif self.final_format == "grib2":
                        # Remove data from pollen if needed
                        var_ds = self.grib2_month_constraint(
                            var_ds, row, st_month=row["start_month"], end_month=row["end_month"])
                        variable_keys = {}
                        for att_name, att_value in row.items():
                            if str(att_name).startswith("grib2:"):
                                variable_keys[att_name[6:]] = str(att_value)
                        self.write_grib2_data(var_ds, self.final_path, time_res, variable_keys)
                    else:
                        raise NotImplementedError(f"Final format {self.final_format} not implemented")
                    self.writing_time += timeit.default_timer() - st_time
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
        SnesEsarchive(ConfigEsarchive(conf_path=config_path)).main()
    except Exception as e:
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Critical error detected {e}, aborting MPI.",)
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Traceback:\n{traceback.format_exc()}")
        sys.stderr.write(f"Traceback:\n{traceback.format_exc()}")

        sys.stdout.flush()
        sys.stderr.flush()

        MPI.COMM_WORLD.Abort(1)


if __name__ == "__main__":
    run()
