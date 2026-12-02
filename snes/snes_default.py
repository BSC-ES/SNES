#!/usr/bin/env python

import sys
import os
from datetime import timedelta, datetime
from eccodes import codes_samples_path
import numpy as np
from pandas import DataFrame, read_csv, Series, isna
import timeit
from mpi4py import MPI
from snes.config import Config, parse_path
from nes import open_netcdf, create_nes, Nes
from copy import deepcopy

# Those values are columns from the variables table that have not to be written as metadata
USED_COLUMNS = [
    "var_name",
    "formula",
    "daily_stats",
    "var_list",
    "levels",
    "surface",
    "vert_interp",
    "horiz_interp",
    "COLOR",
    "PROCS",
    "RANKS",
    "start_month",
    "end_month",
    "an_fc_diff",
    "sum_levels_path",
    "sum_levels",
    "final_path",
    "reduced_path",
    "daily_stats_path",
    "vert_interpolated_path",
    "horiz_interpolated_path",
    "flux",
]
DATE_PATTERNS = ["<dateH>", "<YYYYMMDDHH>", "<date>", "<YYMMDD>", "<dateJ>"]


class Snes(object):
    """
    Attributes
    ----------
    comm : MPI.Communicator
    comm_world : MPI.Communicator
    """

    def __init__(self, config):
        """
        Initialize the SNES class

        Parameters
        ----------
        config : Config
            Configuration object
        """
        self.initial_time = timeit.default_timer()

        self.reading_time = 0.0
        self.calc_time = 0.0
        self.interp_time = 0.0
        self.writing_time = 0.0

        self.comm_world = MPI.COMM_WORLD
        self.master_world = self.comm_world.Get_rank() == 0
        self.rank_world = self.comm_world.Get_rank()
        self.size_world = self.comm_world.Get_size()

        # Development
        self.config = config
        self.time_csv_path = config.arguments.time_info_path
        self.split_method = config.arguments.split_method
        self.nes_method = config.arguments.nes_method

        # INPUTS
        self.order = config.arguments.order
        self.data_type = config.arguments.data_type
        self.original_file = config.arguments.original_file
        self.avoid_first_hours = config.arguments.avoid_first_hours
        self.avoid_last_hours = config.arguments.avoid_last_hours

        self.start_date = config.arguments.start_date
        self.end_date = config.arguments.end_date
        if self.end_date is None:
            self.end_date = self.start_date
        self.chunk_size = config.arguments.chunk_size

        # General
        self.csv_path = config.arguments.csv_path
        if self.master_world:
            csv_info_complete = self.get_csv_info(config.arguments.csv_path)
            self.csv_info = deepcopy(csv_info_complete)
        else:
            csv_info_complete = None
            self.csv_info = None

        # I'm doing the broadcast because it seems that the csv_info['var_list'] have diff order depending on the rank
        self.csv_info = self.comm_world.bcast(self.csv_info, root=0)
        self.variables = self.csv_info["var_name"].to_list()
        self.csv_info = self.get_rank_csv_info(self.csv_info)

        mpi_color_rank = self.get_my_mpi_color()

        self.comm = self.comm_world.Split(mpi_color_rank["color"], mpi_color_rank["new_rank"])
        self.master = self.comm.Get_rank() == 0
        self.rank = self.comm.Get_rank()
        self.size = self.comm.Get_size()

        # VERTICAL INTERPOLATION
        self.vert_interp_type = config.arguments.vert_interp_type
        self.vertical_coordinate = config.arguments.vertical_coordinate
        self.level_list = config.arguments.level_list
        self.extrapolation_options = (
            config.arguments.extrapolation_bottom,
            config.arguments.extrapolation_top,
        )

        # HORIZONTAL INTERPOLATION
        self.dst_grid_from_file = config.arguments.dst_grid_from_file
        self.dst_grid_type = config.arguments.dst_grid_type

        # if dst_grid_type is 'rotated'
        self.centre_lat = config.arguments.centre_lat
        self.centre_lon = config.arguments.centre_lon
        self.west_boundary = config.arguments.west_boundary
        self.south_boundary = config.arguments.south_boundary
        self.inc_rlat = config.arguments.inc_rlat
        self.inc_rlon = config.arguments.inc_rlon

        # if dst_grid_type is 'regular'
        self.lat_orig = config.arguments.lat_orig
        self.lon_orig = config.arguments.lon_orig
        self.n_lat = config.arguments.n_lat
        self.n_lon = config.arguments.n_lon

        # if dst_grid_type is 'regular' or  Global options
        self.inc_lat = config.arguments.inc_lat
        self.inc_lon = config.arguments.inc_lon

        # Lambert conformal conic options
        self.lat_1 = config.arguments.lat_1
        self.lat_2 = config.arguments.lat_2
        self.lat_0 = config.arguments.lat_0

        # Mercator options
        self.lat_ts = config.arguments.lat_ts

        # Lambert conformal conic and Mercator options
        self.lon_0 = config.arguments.lon_0
        self.nx = config.arguments.nx
        self.ny = config.arguments.ny
        self.inc_x = config.arguments.inc_x
        self.inc_y = config.arguments.inc_y
        self.x_0 = config.arguments.x_0
        self.y_0 = config.arguments.y_0

        self.horiz_interp_type = config.arguments.horiz_interp_type
        self.num_nearest_neighbours = config.arguments.num_nearest_neighbours
        self.weight_matrix_path = config.arguments.weight_matrix_path
        if config.arguments.erase_weight_matrix and os.path.isfile(self.weight_matrix_path):
            if self.master_world:
                os.remove(self.weight_matrix_path)

        # OUTPUTS
        self.compression_level = config.arguments.compression_level
        self.parallel_write = config.arguments.parallel_write
        self.reduced_path = config.arguments.reduced_path
        self.daily_stats_path = config.arguments.daily_stats_path
        self.sum_levels_path = config.arguments.sum_levels_path
        self.vert_interpolated_path = config.arguments.vert_interpolated_path
        self.horiz_interpolated_path = config.arguments.horiz_interpolated_path
        self.final_path = config.arguments.final_path
        self.final_format = config.arguments.final_format

        # Grib2
        self.grib2_type = config.arguments.grib2_type
        self.grib2_template = self.parse_abs_path(config.arguments.grib2_template)
        if self.grib2_template is None:
            self.grib2_template = os.path.join(codes_samples_path(), "GRIB2.tmpl")
        self.grib2_keys = self.parse_abs_path(config.arguments.grib2_keys)

        if self.master_world:
            print(self)
            sys.stdout.flush()
            if not self.check_configuration(csv_info_complete):
                self.comm_world.Abort(1)
        self.comm_world.Barrier()

        # Dropping levels from formula if them are equals
        unique_levels = [list(x) for x in set(tuple(x) for x in self.csv_info["levels"])]
        if len(unique_levels) == 1:
            self.first_level = unique_levels[0][0]
            self.last_level = unique_levels[0][1]
            if self.first_level == self.last_level and self.first_level is None:
                self.csv_info["formula"] = self.csv_info["formula"].str.replace(
                    "[:, :]", "", regex=False)
            elif self.first_level == self.last_level and self.first_level is not None:
                self.csv_info["formula"] = self.csv_info["formula"].str.replace(
                    f"[:, {self.first_level}]", "", regex=False)
            else:
                if self.first_level is None:
                    aux_first_level = ""
                else:
                    aux_first_level = self.first_level
                if self.last_level is None:
                    aux_last_level = ""
                else:
                    aux_last_level = self.last_level
                self.csv_info["formula"] = self.csv_info["formula"].str.replace(
                    f"[:, {aux_first_level}:{aux_last_level}]",
                    "",
                    regex=False,
                )
        else:
            self.first_level = None
            self.last_level = None
        # self.needed_vars = self.get_needed_vars(self.csv_info['var_list'])
        self.needed_vars = None

        if self.start_date is None:
            self.start_date = datetime(year=1986, month=11, day=29, hour=0)
        if self.end_date is None:
            self.end_date = deepcopy(self.start_date)

    def __str__(self):
        """
        Print SNES object

        Returns
        -------
        str
            Snes initialization information
        """
        msg = "SNES main\n"
        msg += "\tOrder:\n"
        msg += f"\t\t{self.order}\n"
        msg += "\tInputs:\n"
        msg += f"\t\tOriginal file: {self.original_file}\n"
        if self.start_date is not None:
            msg += f"\t\t\tStart date: {self.start_date}\n"
        msg += f"\t\tSpinup (hours): {self.avoid_first_hours}\n"
        msg += f"\t\tAvoid last hours (hours): {self.avoid_last_hours}\n"
        msg += f"\t\tVar list: {self.variables}\n"
        if "vert_interp" in self.order or "horiz_interp" in self.order:
            msg += "\tInterpolation:\n"
            if "vert_interp" in self.order:
                msg += "\t\tVertical interpolation:\n"
                msg += f"\t\t\tInterpolation type: {self.vert_interp_type}\n"
                msg += f"\t\t\tVertical coordinate: {self.vertical_coordinate}\n"
                msg += f"\t\t\tNew vertical levels: {self.level_list}\n"
                msg += f"\t\t\tExtrapolation: {self.extrapolation_options}\n"
            if "horiz_interp" in self.order:
                msg += "\t\tHorizontal interpolation:\n"
                msg += f"\t\t\tInterpolation type: {self.horiz_interp_type}\n"
                if self.horiz_interp_type == "NearestNeighbours":
                    msg += f"\t\t\t\tNum of neighbours: {self.num_nearest_neighbours}\n"
                if self.dst_grid_from_file is not None:
                    msg += f"\t\t\tProjection from file: {self.dst_grid_from_file}\n"
                else:
                    msg += f"\t\t\tProjection: {self.dst_grid_type}\n"
                    if self.dst_grid_type == "lat_lon":
                        msg += f"\t\t\t\tlat_orig: {self.lat_orig}\n"
                        msg += f"\t\t\t\tlon_orig: {self.lon_orig}\n"
                        msg += f"\t\t\t\tinc_lat: {self.inc_lat}\n"
                        msg += f"\t\t\t\tinc_lon: {self.inc_lon}\n"
                        msg += f"\t\t\t\tn_lat: {self.n_lat}\n"
                        msg += f"\t\t\t\tn_lon: {self.n_lon}\n"
                    elif self.dst_grid_type == "rotated":
                        msg += f"\t\t\t\tcentre_lat: {self.centre_lat}\n"
                        msg += f"\t\t\t\tcentre_lon: {self.centre_lon}\n"
                        msg += f"\t\t\t\twest_boundary: {self.west_boundary}\n"
                        msg += f"\t\t\t\tsouth_boundary: {self.south_boundary}\n"
                        msg += f"\t\t\t\tinc_rlat: {self.inc_rlat}\n"
                        msg += f"\t\t\t\tinc_rlon: {self.inc_rlon}\n"
                    elif self.dst_grid_type == "lcc":
                        msg += f"\t\t\t\tlat_1: {self.lat_1}\n"
                        msg += f"\t\t\t\tlat_2: {self.lat_2}\n"
                        msg += f"\t\t\t\tlon_0: {self.lon_0}\n"
                        msg += f"\t\t\t\tlat_0: {self.lat_0}\n"
                        msg += f"\t\t\t\tnx: {self.nx}\n"
                        msg += f"\t\t\t\tny: {self.ny}\n"
                        msg += f"\t\t\t\tinc_x: {self.inc_x}\n"
                        msg += f"\t\t\t\tinc_y: {self.inc_y}\n"
                        msg += f"\t\t\t\tx_0: {self.x_0}\n"
                        msg += f"\t\t\t\ty_0: {self.y_0}\n"
                    elif self.dst_grid_type == "mercator":
                        msg += f"\t\t\t\tlat_ts: {self.lat_ts}\n"
                        msg += f"\t\t\t\tlon_0: {self.lon_0}\n"
                        msg += f"\t\t\t\tnx: {self.nx}\n"
                        msg += f"\t\t\t\tny: {self.ny}\n"
                        msg += f"\t\t\t\tinc_x: {self.inc_x}\n"
                        msg += f"\t\t\t\tinc_y: {self.inc_y}\n"
                        msg += f"\t\t\t\tx_0: {self.x_0}\n"
                        msg += f"\t\t\t\ty_0: {self.y_0}\n"
                    elif self.dst_grid_type == "global":
                        msg += f"\t\t\t\tinc_lat: {self.inc_lat}\n"
                        msg += f"\t\t\t\tinc_lon: {self.inc_lon}\n"
                if self.weight_matrix_path is not None:
                    msg += f"\t\tWeight Matrix path: {self.weight_matrix_path}\n"
        msg += "\tOutputs:\n"
        if self.reduced_path is not None:
            msg += f"\t\tReduced path: {self.reduced_path}\n"
        if self.daily_stats_path is not None and "daily_stats" in self.order:
            msg += f"\t\tDaily statistics path: {self.daily_stats_path}\n"
        if self.vert_interpolated_path is not None and "vert_interp" in self.order:
            msg += f"\t\tVertical interpolated path: {self.vert_interpolated_path}\n"
        if self.horiz_interpolated_path is not None and "horiz_interp" in self.order:
            msg += f"\t\tHorizontal interpolated path: {self.horiz_interpolated_path}\n"
        if self.final_path is not None:
            msg += f"\t\tFinal path: {self.final_path}\n"
            if self.final_format == "grib2":
                msg += f"\t\t\tFinal format: {self.final_format}\n"
                if self.grib2_template is not None:
                    msg += f"\t\t\tGrib template: {self.grib2_template}\n"
                else:
                    raise ValueError("Grib2 output needs the grib2 template")
                if self.grib2_keys is not None:
                    msg += f"\t\t\tGrib keys: {self.grib2_keys}\n"
                else:
                    raise ValueError("Grib2 output needs the grib2 keys")
        msg += f"\t\tCompression level: {self.compression_level}\n"
        msg += f"\t\tParallel write: {self.parallel_write}\n"

        return msg

    def check_configuration(self, csv_info, errors_list=None, warnings_list=None):
        nan_values = ["None", "", None, np.nan]
        if errors_list is None:
            errors_list = []
        if warnings_list is None:
            warnings_list = []

        do_horiz_interp = "horiz_interp" in self.order and csv_info["horiz_interp"].sum() > 0
        do_vert_interp = "vert_interp" in self.order and csv_info["vert_interp"].sum() > 0

        if self.start_date is None:
            if not os.path.exists(self.original_file):
                errors_list.append(f"Original file not found: {self.original_file}")
        else:
            date_options = ["<dateH>", "<YYYYMMDDHH>", "<date>", "<YYMMDD>", "<dateJ>"]
            found = False
            for option in date_options:
                if option in self.original_file:
                    found = True
            if not found:
                errors_list.append(
                    "Start date have been set but original file has not any date pattern: "
                    + f"original_file: '{self.original_file}' "
                    + f"available patterns: {date_options}"
                )

        if do_vert_interp:
            kind_list = [
                "linear",
                "nearest",
                "nearest-up",
                "zero",
                "slinear",
                "quadratic",
                "cubic",
                "previous",
                "next",
            ]
            if self.vert_interp_type not in kind_list:
                errors_list.append(f"Unknown vertical interpolation type {self.vert_interp_type}. "
                                   f"Use one of {kind_list}")
            if self.vertical_coordinate in nan_values:
                errors_list.append("Not vertical coordinate set.")
            if self.level_list in nan_values:
                errors_list.append("Not vertical levels set.")
        else:
            if self.vertical_coordinate not in nan_values:
                warnings_list.append("vertical_coordinate is set but not vertical interpolation is selected")
            if self.level_list not in nan_values:
                warnings_list.append("level_list is set but not vertical interpolation is selected")

        if do_horiz_interp:
            if self.dst_grid_from_file not in nan_values:
                if not os.path.exists(self.dst_grid_from_file):
                    errors_list.append(f"Destination grid '{self.dst_grid_from_file}' not found")
                if self.dst_grid_type not in nan_values:
                    warnings_list.append("dst_grid_type is filled but nos used (used grid from file)")
            else:
                if self.dst_grid_type in nan_values:
                    errors_list.append("No horizontal interpolation dst_grid_type defined")
                elif self.dst_grid_type == "lat_lon":
                    if self.lat_orig in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'lat_orig' parameter")
                    if self.lon_orig in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'lon_orig' parameter")
                    if self.n_lat in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'n_lat' parameter")
                    if self.n_lon in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'n_lon' parameter")
                    if self.inc_lat in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'inc_lat' parameter")
                    if self.inc_lon in nan_values:
                        errors_list.append("Regular lat lon projection needs the 'inc_lon' parameter")
                elif self.dst_grid_type == "rotated":
                    if self.centre_lat in nan_values:
                        errors_list.append("Rotated pole projection needs the 'centre_lat' parameter")
                    if self.centre_lon in nan_values:
                        errors_list.append("Rotated pole projection needs the 'centre_lon' parameter")
                    if self.west_boundary in nan_values:
                        errors_list.append("Rotated pole projection needs the 'west_boundary' parameter")
                    if self.south_boundary in nan_values:
                        errors_list.append("Rotated pole projection needs the 'south_boundary' parameter")
                    if self.inc_rlat in nan_values:
                        errors_list.append("Rotated pole projection needs the 'inc_rlat' parameter")
                    if self.inc_rlon in nan_values:
                        errors_list.append("Rotated pole projection needs the 'inc_rlon' parameter")
                elif self.dst_grid_type == "lcc":
                    if self.lat_1 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'lat_1' parameter")
                    if self.lat_2 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'lat_2' parameter")
                    if self.lon_0 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'lon_0' parameter")
                    if self.lat_0 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'lat_0' parameter")
                    if self.nx in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'nx' parameter")
                    if self.ny in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'ny' parameter")
                    if self.inc_x in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'inc_x' parameter")
                    if self.inc_y in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'inc_y' parameter")
                    if self.x_0 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'x_0' parameter")
                    if self.y_0 in nan_values:
                        errors_list.append("Lambert Conformal Conic projection needs the 'y_0' parameter")
                elif self.dst_grid_type == "mercator":
                    if self.lat_ts in nan_values:
                        errors_list.append("Mercator projection needs the 'lat_ts' parameter")
                    if self.lon_0 in nan_values:
                        errors_list.append("Mercator projection needs the 'lon_0' parameter")
                    if self.nx in nan_values:
                        errors_list.append("Mercator projection needs the 'nx' parameter")
                    if self.ny in nan_values:
                        errors_list.append("Mercator projection needs the 'ny' parameter")
                    if self.inc_x in nan_values:
                        errors_list.append("Mercator projection needs the 'inc_x' parameter")
                    if self.inc_y in nan_values:
                        errors_list.append("Mercator projection needs the 'inc_y' parameter")
                    if self.x_0 in nan_values:
                        errors_list.append("Mercator projection needs the 'x_0' parameter")
                    if self.y_0 in nan_values:
                        errors_list.append("Mercator projection needs the 'y_0' parameter")
                elif self.dst_grid_type == "global":
                    if self.inc_lat in nan_values:
                        errors_list.append("Global projection needs the 'inc_lat' parameter")
                    if self.inc_lon in nan_values:
                        errors_list.append("Global projection needs the 'inc_lon' parameter")
                else:
                    errors_list.append(f"Unknown dst_grid_type option '{self.dst_grid_type}'")
        else:
            if self.dst_grid_from_file not in nan_values:
                warnings_list.append("dst_grid_from_file is set but horizontal interpolation is not selected")
            if self.dst_grid_type not in nan_values:
                warnings_list.append("dst_grid_type is set but horizontal interpolation is not selected")

        if self.final_format == "netcdf":
            if not isinstance(self.compression_level, int):
                errors_list.append("Compression level must be an integer from 0 to 9.")
            else:
                if 0 >= self.compression_level > 9:
                    errors_list.append("Compression level must be an integer from 0 to 9.")
                elif self.compression_level > 0:
                    if self.parallel_write:
                        warnings_list.append("Parallel write cannot be compressed.")

        elif self.final_format == "grib2":
            if self.final_path in nan_values:
                errors_list.append("Grib2 format is selected but final_path is not set.")
            if self.grib2_keys in nan_values:
                errors_list.append("Grib2 format is selected but grib2_keys is not set.")
            else:
                if not os.path.exists(self.grib2_keys):
                    errors_list.append(f"Grib2 keys file not found: {self.grib2_keys}")
            if self.grib2_template in nan_values:
                errors_list.append("Grib2 format is selected but grib2_template is not set.")
            else:
                if not os.path.exists(self.grib2_template):
                    errors_list.append(f"Grib2 template file not found: {self.grib2_template}")

        if len(warnings_list) > 0:
            msg = "===================================================\n"
            msg += "Warnings in the configuration"
            for err_msg in warnings_list:
                msg += f"\n\t{err_msg}"
            msg = "\n===================================================\n"
            sys.stdout.write(msg)
            sys.stderr.write(msg)

        if len(errors_list) > 0:
            msg = "!!!!! Wrong configuration !!!!!"
            for err_msg in errors_list:
                msg += f"\n\t{err_msg}"
            sys.stdout.write(msg)
            sys.stderr.write(msg)
            return False

        return True

    @staticmethod
    def parse_abs_path(path):
        """
        Complete the path by adding the templates directory path

        Parameters
        ----------
        path : str, None
            Path to parse

        Returns
        -------
        str, None
            Parsed path
        """
        if path is not None and path[0] != os.pathsep:
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)),), "templates", path)
        return path

    def get_my_mpi_color(self):
        """
        Calculate the MPI split parameters color and new_rank

        Returns
        -------
        dict
            Dictionary with 'color' and 'new_rank' as keys
        """
        # Color
        color = np.unique(self.csv_info["COLOR"])
        if len(color) > 1:
            raise RuntimeError(f"Some Error occurs in:\n{self.csv_info}")
        else:
            color = color[0]

        # Rank
        rank_array = list(self.csv_info["RANKS"])
        max_length = max([len(row) for row in rank_array])

        for row in rank_array:
            while len(row) < max_length:
                row.append(None)
        rank_array = np.array(rank_array)

        new_rank = np.unique(np.where(rank_array == self.rank_world)[1])
        if len(new_rank) > 1:
            raise RuntimeError(f"Some Error occurs in:\n{self.csv_info}")
        else:
            new_rank = new_rank[0]

        return {"color": color, "new_rank": new_rank}

    def print_times(self):
        """
        Function to print the partial and total times.
        """
        total_time_aux = timeit.default_timer() - self.initial_time

        if self.size_world != self.size:
            # PARTIAL TIMES
            total_time = self.comm.gather(total_time_aux, root=0)
            read_time = self.comm.gather(self.reading_time, root=0)
            calc_time = self.comm.gather(self.calc_time, root=0)
            interp_time = self.comm.gather(self.interp_time, root=0)
            write_time = self.comm.gather(self.writing_time, root=0)

            if self.master:
                total_time = max(total_time)
                read_time = max(read_time)
                calc_time = max(calc_time)
                interp_time = max(interp_time)
                write_time = max(write_time)

                msg = "{vars} times {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                    min=int(total_time // 60),
                    sec=total_time - (int(total_time // 60) * 60),
                    tot=total_time,
                    vars=self.csv_info["var_name"].to_list(),
                )

                msg += (
                    "\t{vars} Reading time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                        min=int(read_time // 60),
                        sec=read_time - (int(read_time // 60) * 60),
                        tot=read_time,
                        vars=self.csv_info["var_name"].to_list(),
                    )
                )

                msg += "\t{vars} Calculation time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                    min=int(calc_time // 60),
                    sec=calc_time - (int(calc_time // 60) * 60),
                    tot=calc_time,
                    vars=self.csv_info["var_name"].to_list(),
                )

                msg += "\t{vars} Interpolation time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                    min=int(interp_time // 60),
                    sec=interp_time - (int(interp_time // 60) * 60),
                    tot=interp_time,
                    vars=self.csv_info["var_name"].to_list(),
                )

                msg += (
                    "\t{vars} Writing time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                        min=int(write_time // 60),
                        sec=write_time - (int(write_time // 60) * 60),
                        tot=write_time,
                        vars=self.csv_info["var_name"].to_list(),
                    )
                )
                print(msg)
                sys.stdout.flush()

        # TOTAL TIMES
        self.comm_world.Barrier()

        total_time = self.comm_world.gather(total_time_aux, root=0)
        read_time = self.comm_world.gather(self.reading_time, root=0)
        calc_time = self.comm_world.gather(self.calc_time, root=0)
        interp_time = self.comm_world.gather(self.interp_time, root=0)
        write_time = self.comm_world.gather(self.writing_time, root=0)
        if self.master_world:
            total_time_max = max(total_time)
            read_time_max = max(read_time)
            calc_time_max = max(calc_time)
            interp_time_max = max(interp_time)
            write_time_max = max(write_time)
            msg = "TOTAL time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                min=int(total_time_max // 60),
                sec=total_time_max - (int(total_time_max // 60) * 60),
                tot=total_time_max,
            )

            msg += "\tReading time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                min=int(read_time_max // 60),
                sec=read_time_max - (int(read_time_max // 60) * 60),
                tot=read_time_max,
            )

            msg += "\tCalculation time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                min=int(calc_time_max // 60),
                sec=calc_time_max - (int(calc_time_max // 60) * 60),
                tot=calc_time_max,
            )

            msg += "\tInterpolation time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                min=int(interp_time_max // 60),
                sec=interp_time_max - (int(interp_time_max // 60) * 60),
                tot=interp_time_max,
            )

            msg += "\tWriting time {min:02d}:{sec:06.3f} ({tot:.3f}s)\n".format(
                min=int(write_time_max // 60),
                sec=write_time_max - (int(write_time_max // 60) * 60),
                tot=write_time_max,
            )
            print(msg)
            sys.stdout.flush()
            if self.time_csv_path is not None:
                time_info = {
                    "Total": total_time,
                    "Reading": read_time,
                    "Calculating": calc_time,
                    "Interpolating": interp_time,
                    "Writing": write_time,
                }
                time_info = DataFrame(time_info)
                path_aux = self.time_csv_path.replace("<SIZE>", f"{str(self.size_world).zfill(4)}")
                path_aux = path_aux.replace("<SPLIT_METHOD>", f"{self.split_method}")
                path_aux = path_aux.replace("<NES_METHOD>", f"{self.nes_method}")
                time_info.to_csv(path_aux)
        return True

    def get_csv_info(self, csv_path):
        """
        Read the CSV file that contains all the variable specifications.

        If some of the used columns is not set in the CSV will be filled with the default configuration.

        Parameters
        ----------
        csv_path : str
            Path to the CSV file that contains all the information.

        Returns
        -------
        DataFrame
            Table with the output variables as rows and information on columns.
        """
        if not os.path.exists(csv_path):
            raise FileNotFoundError(csv_path)

        csv_info = read_csv(csv_path, sep=";")
        csv_info["var_list"] = [[] for _ in range(len(csv_info))]
        csv_info["levels"] = [[] for _ in range(len(csv_info))]
        csv_info["surface"] = None

        # Parse formulas
        for i, row in csv_info.iterrows():
            formula, var_list, levels = self.parse_formula(row["formula"])
            csv_info.at[i, "formula"] = formula
            csv_info.at[i, "var_list"] = list(set(var_list))
            csv_info.at[i, "levels"] = levels
            csv_info.at[i, "surface"] = len(levels) >= 2 and levels[0] is not None and levels[0] == levels[1]

        # Set default values for missing columns
        defaults = {
            "start_month": 1,
            "end_month": 12,
            "daily_stats": "",
            "sum_levels": False,
            "vert_interp": False,
            "horiz_interp": False,
            "flux": False,
            "reduced_path": True,
            "daily_stats_path": True,
            "sum_levels_path": True,
            "vert_interpolated_path": True,
            "horiz_interpolated_path": True,
            "final_path": True,
        }

        for col, default in defaults.items():
            if col not in csv_info.columns:
                csv_info[col] = default
            else:
                if isinstance(default, bool):
                    csv_info[col] = csv_info[col].apply(
                        lambda x: (
                            default
                            if isna(x)
                            else str(x).strip().lower()
                            in ["true", "t", "yes", "y", "si", "s", "1"]
                        )
                    )
                else:
                    csv_info[col].fillna(default, inplace=True)

        # Check surface + vert_interp
        for i, row in csv_info.iterrows():
            if row["surface"] is True and row["vert_interp"] is True:
                raise ValueError(f"Surface data cannot be interpolated vertically: \n{row}")

        csv_info = self.add_process_distribution(csv_info)

        return csv_info

    def add_process_distribution(self, csv_info):
        """
        Add the process distribution parameters to the variables table.

        This function adds the 'RANK', 'COLOR' and 'PROCS' columns.

        Parameters
        ----------
        csv_info : DataFrame
            Table with the output variables as rows and information on columns.

        Returns
        -------
        DataFrame
            Table with the new columns added
        """
        if self.split_method == "default":
            csv_info = self.add_process_distribution_default(csv_info)
        elif self.split_method == "serial":
            csv_info = self.add_process_distribution_serial(csv_info)
        elif self.split_method == "balanced":
            csv_info = self.add_process_distribution_balanced(csv_info)
        else:
            raise ValueError(f"Split method not valid {self.split_method}")
        return csv_info

    # noinspection DuplicatedCode
    def add_process_distribution_default(self, csv_info):
        """
        Calculate the default process distribution.

        This means that the surface variables will be calculated using a single process to all of them and the rest ones
        will split the available processes into the amount of variables selected

        Parameters
        ----------
        csv_info : DataFrame
            Table with the output variables as rows and information on columns.

        Returns
        -------
        DataFrame
            Table with the new columns added
        """
        # Color for MPI Split
        surface_len = len(csv_info.loc[csv_info["surface"].isin([True])])
        if 1 <= surface_len < len(csv_info):
            surface_split = True
        else:
            surface_split = False

        csv_info["COLOR"] = -999
        csv_info["PROCS"] = -999
        csv_info["RANKS"] = [[] for _ in range(len(csv_info))]
        count = 0
        var_count = 0
        if surface_split:
            rank_count = 1
            color_count = 1
        else:
            rank_count = 0
            color_count = 0
        split_vars = len(csv_info.loc[csv_info["surface"].isin([False])])
        if split_vars == 0:
            split_vars = len(csv_info.loc[csv_info["surface"].isin([True])])
        for i, row in csv_info.iterrows():
            if self.size_world == 1:
                # Serial Case
                csv_info.loc[i, "COLOR"] = 0
                csv_info.loc[i, "PROCS"] = 1
                csv_info.loc[i, "RANKS"].extend([0])
            else:
                # Parallel Case
                if surface_split:
                    size_world = self.size_world - 1
                    if row["surface"] is True:
                        # All surfaces same color
                        csv_info.loc[i, "COLOR"] = 0
                        csv_info.loc[i, "PROCS"] = 1
                        csv_info.loc[i, "RANKS"].extend([0])
                    else:
                        count += 1
                        if split_vars <= size_world:
                            # More process than variables
                            csv_info.loc[i, "COLOR"] = count
                            csv_info.loc[i, "PROCS"] = size_world // split_vars
                            rest_procs = size_world % split_vars
                            if rest_procs != 0:
                                if count <= rest_procs:
                                    csv_info.loc[i, "PROCS"] += 1
                            pre_rank_count = rank_count
                            rank_count += csv_info.loc[i, "PROCS"]
                            while pre_rank_count < rank_count:
                                csv_info.loc[i, "RANKS"].extend([pre_rank_count])
                                pre_rank_count += 1
                        else:
                            # Less process than variables
                            var_count += 1
                            csv_info.loc[i, "PROCS"] = 1
                            vars_per_proc = split_vars // size_world
                            rest_procs = split_vars % size_world
                            if rest_procs != 0 and color_count <= rest_procs:
                                vars_per_proc += 1

                            csv_info.loc[i, "COLOR"] = color_count
                            csv_info.loc[i, "RANKS"].extend([color_count])
                            if var_count >= vars_per_proc:
                                # New color reset variables
                                color_count += 1
                                var_count = 0
                else:
                    size_world = self.size_world
                    count += 1
                    if split_vars <= size_world:
                        # More process than variables
                        csv_info.loc[i, "COLOR"] = count
                        csv_info.loc[i, "PROCS"] = size_world // split_vars
                        rest_procs = size_world % split_vars
                        if rest_procs != 0:
                            if count <= rest_procs:
                                csv_info.loc[i, "PROCS"] += 1
                        pre_rank_count = rank_count
                        rank_count += csv_info.loc[i, "PROCS"]
                        while pre_rank_count < rank_count:
                            csv_info.loc[i, "RANKS"].extend([pre_rank_count])
                            pre_rank_count += 1
                    else:
                        # Less process than variables
                        var_count += 1
                        csv_info.loc[i, "PROCS"] = 1
                        vars_per_proc = split_vars // size_world
                        rest_procs = split_vars % size_world
                        if rest_procs != 0 and color_count <= rest_procs:
                            vars_per_proc += 1

                        csv_info.loc[i, "COLOR"] = color_count
                        csv_info.loc[i, "RANKS"].extend([color_count])
                        if var_count >= vars_per_proc:
                            # New color reset variables
                            color_count += 1
                            var_count = 0
        return csv_info

    def add_process_distribution_serial(self, csv_info):
        """
        Calculate the default process distribution.

        SNES will use the total amount of processes to calculate all the variables one after the other.

        Parameters
        ----------
        csv_info : DataFrame
            Table with the output variables as rows and information on columns.

        Returns
        -------
        DataFrame
            Table with the new columns added
        """
        csv_info["COLOR"] = 0
        csv_info["PROCS"] = self.size_world
        csv_info["RANKS"] = [[] for _ in range(len(csv_info))]

        for i, row in csv_info.iterrows():
            csv_info.loc[i, "RANKS"].extend(range(self.size_world))

        return csv_info

    # noinspection DuplicatedCode
    def add_process_distribution_balanced(self, csv_info):
        """
        Calculate the default process distribution.

        This means that the surface variables will be calculated using a single process to all of them and the rest ones
        will split the available processes into the amount of variables selected

        Parameters
        ----------
        csv_info : DataFrame
            Table with the output variables as rows and information on columns.

        Returns
        -------
        DataFrame
            Table with the new columns added
        """
        # Color for MPI Split
        csv_info["COLOR"] = -999
        csv_info["PROCS"] = -999
        csv_info["RANKS"] = [[] for _ in range(len(csv_info))]
        count = 0
        var_count = 0

        rank_count = 0
        color_count = 0

        split_vars = len(csv_info.loc[csv_info["surface"].isin([False])])
        if split_vars == 0:
            split_vars = len(csv_info.loc[csv_info["surface"].isin([True])])
        for i, row in csv_info.iterrows():
            if self.size_world == 1:
                # Serial Case
                csv_info.loc[i, "COLOR"] = 0
                csv_info.loc[i, "PROCS"] = 1
                csv_info.loc[i, "RANKS"].extend([0])
            else:
                size_world = self.size_world
                count += 1
                if split_vars <= size_world:
                    # More process than variables
                    csv_info.loc[i, "COLOR"] = count
                    csv_info.loc[i, "PROCS"] = size_world // split_vars
                    rest_procs = size_world % split_vars
                    if rest_procs != 0:
                        if count <= rest_procs:
                            csv_info.loc[i, "PROCS"] += 1
                    pre_rank_count = rank_count
                    rank_count += csv_info.loc[i, "PROCS"]
                    while pre_rank_count < rank_count:
                        csv_info.loc[i, "RANKS"].extend([pre_rank_count])
                        pre_rank_count += 1
                else:
                    # Less process than variables
                    var_count += 1
                    csv_info.loc[i, "PROCS"] = 1
                    vars_per_proc = split_vars // size_world
                    rest_procs = split_vars % size_world
                    if rest_procs != 0 and color_count <= rest_procs:
                        vars_per_proc += 1

                    csv_info.loc[i, "COLOR"] = color_count
                    csv_info.loc[i, "RANKS"].extend([color_count])
                    if var_count >= vars_per_proc:
                        # New color reset variables
                        color_count += 1
                        var_count = 0
        return csv_info

    def get_rank_csv_info(self, csv_info):
        """
        Short, if needed, the variables table into the variables that the rank has to calculate.

        Parameters
        ----------
        csv_info : DataFrame
            Table with the output variables as rows and information on columns.

        Returns
        -------
        DataFrame
            Table with the variables to be calculated by this rank
        """
        # rank_array = np.array([np.array(arr) for arr in csv_info['RANKS']])
        rank_array = list(csv_info["RANKS"])

        row_lengths = []

        for row in rank_array:
            row_lengths.append(len(row))

        max_length = max(row_lengths)
        for row in rank_array:
            while len(row) < max_length:
                row.append(None)

        balanced_array = np.array(rank_array)

        csv_info = csv_info.loc[np.where(balanced_array == self.rank_world)[0]]

        # Add 'grib2:' columns to non-writing it.
        for col_name in csv_info.columns:
            if col_name.startswith("grib2:"):
                USED_COLUMNS.append(col_name)
        return csv_info

    @staticmethod
    def get_needed_vars(var_list_serie):
        """
        Make a list of the variables to be read

        Parameters
        ----------
        var_list_serie : Series
            Pandas Series with the lists of variables used.

        Returns
        -------
        list
            List of the variables that will be used in the future
        """
        var_list = list(set([item for sublist in var_list_serie for item in sublist]))

        # if self.vertical_coordinate is not None:
        #     var_list.append(self.vertical_coordinate)

        return var_list

    # noinspection DuplicatedCode
    def parse_formula(self, formula):
        """
        Transform the passed formula into a usable one with eval.

        Parameters
        ----------
        formula : str
            Formula to parse

        Returns
        -------
        str
            Parsed formula
        """
        formula_list = []
        var_list = []
        var_level_list = []
        done = False
        first = True
        while not done:
            # Searching for first variable
            idx_var_first = formula.find("<")
            # idx_var_first < 0 means no variable or single variable without pattern
            if idx_var_first < 0:
                done = True
                if first:
                    orig_var = formula
                    idx_lvl_first = orig_var.find("[")
                    if idx_lvl_first < 0:
                        # No level
                        orig_var_lvl = "[:, :]"
                    else:
                        idx_lvl_last = orig_var.find("]")
                        orig_var_lvl = f"[:, {orig_var[idx_lvl_first + 1:idx_lvl_last]}]"
                        orig_var = orig_var[:idx_lvl_first]
                    var_level_list.append(orig_var_lvl)

                    var_list.append(orig_var)
                    formula_list.append(self.get_orig_var_pattern().format(orig_var, orig_var_lvl))
                else:
                    # Append end of formula
                    formula_list.append(formula)
            else:
                idx_var_last = formula.find(">")
                formula_list.append(formula[:idx_var_first])

                orig_var = formula[idx_var_first + 1:idx_var_last]
                idx_lvl_first = orig_var.find("[")
                if idx_lvl_first < 0:
                    # No level
                    orig_var_lvl = "[:, :]"
                else:
                    idx_lvl_last = orig_var.find("]")
                    orig_var_lvl = f"[:, {orig_var[idx_lvl_first + 1:idx_lvl_last]}]"
                    orig_var = orig_var[:idx_lvl_first]
                var_level_list.append(orig_var_lvl)

                var_list.append(orig_var)
                formula_list.append(self.get_orig_var_pattern().format(orig_var, orig_var_lvl))
                formula = formula[idx_var_last + 1:]
            first = False
        parsed_formula = "".join(formula_list)
        # Checking vertical levels
        var_level_list = np.unique(var_level_list)
        if len(var_level_list) == 1:
            # Unique levels on formula
            # "0" -> ['0']; "0:-1" -> ['0', '-1']
            levels = var_level_list[0].replace("[:, ", "").replace("]", "").split(":")
            first_level = levels[0]
            if first_level == "":
                first_level = None
            else:
                first_level = int(first_level)
            if len(levels) == 1:
                # Single level
                level_limits = [first_level, first_level]
            elif len(levels) == 2:
                last_level = levels[1]
                if last_level == "":
                    last_level = None
                else:
                    last_level = int(last_level)
                level_limits = [first_level, last_level]
            else:
                raise ValueError(f"ERROR!!! Some variable has wrong levels: {var_level_list[0]}")
            # # Dropping levels from formula
            # parsed_formula = parsed_formula.replace(var_level_list[0], '')
        else:
            # Different levels on formula
            level_limits = [None, None]
        return parsed_formula, var_list, level_limits

    @staticmethod
    def get_orig_var_pattern():
        """
        Get the variable access pattern to calculate the variable data.

        Returns
        -------
        str
            pattern of how to access the variable data to be used in the eval function.
        """
        return "orig_ds.variables['{0}']['data']{1}"

    @staticmethod
    def get_time_resolution(time_array):
        """
        Calculate the time resolution: hourly, 3hourly, ....

        Parameters
        ----------
        time_array : List
            Lis of time stamps

        Returns
        -------
        str
            Temporal resolution of the data
        """
        if len(time_array) == 1:
            return "daily"
        hours = (time_array[1] - time_array[0]).seconds // 3600
        if hours == 1:
            time_res = "hourly"
        else:
            time_res = f"{hours}hourly"
        return time_res

    def get_variable_data(self, orig_ds, row, time_res):
        """
        Calculate the variable data

        Parameters
        ----------
        orig_ds : Nes
            Original data
        row : Series
            Variable information to be calculated.
        time_res : str
            Resultant time resolution

        Returns
        -------
        Nes
            Variable data
        """
        var_data = eval(row["formula"])

        # For 3D fields we suppose that the dimensions are (time, Y, X)
        if len(var_data.shape) == 3:
            var_data = var_data.reshape((var_data.shape[0], 1, var_data.shape[1], var_data.shape[2]))

        var_ds = orig_ds.copy(copy_vars=False)
        data_info = {row["var_name"]: {"data": var_data}}
        for attr_name, attr_value in row.items():
            if attr_name not in USED_COLUMNS:
                data_info[row["var_name"]][str(attr_name)] = attr_value

        var_ds.variables = data_info

        # Formatting
        orig_levels = deepcopy(orig_ds.lev)
        orig_levels["data"] = np.arange(var_data.shape[1])
        var_ds.set_levels(orig_levels)
        var_ds.set_communicator(self.comm)

        # Cleaning original variables
        orig_ds.keep_vars(self.needed_vars)

        return var_ds, time_res

    def apply_data_type(self, var_ds):
        """Apply an explicit type, or keep native arrays and align NES metadata.

        With no forced type, calculations retain NumPy's normal type promotion.
        Matching metadata prevents NES from casting results to an old input type.
        """
        if self.data_type is not None:
            var_ds.to_dtype(self.data_type)
        else:
            for info in var_ds.variables.values():
                if isinstance(info["data"], np.ndarray):
                    info["dtype"] = info["data"].dtype

    def write_netcdf_data(self, var_ds, path_pattern, time_res, nc_type="NES"):
        """
        Write the data in NetCDF format.

        Parameters
        ----------
        nc_type : str
            Conventions for a netCDF file. NES: CF conventions.
            Accepteds: CAMS_RA, MONARCH, CMAQ, WRF_CHEM, MOCAGE, NES
        var_ds : Nes
            Data to be written
        path_pattern : str
            Sting with the output path as pattern
        time_res : str
            String with the time resolution. hourly, 3hourly, ...
        """
        if nc_type == "netcdf":
            nc_type = "NES"
        # NetCDF path
        netcdf_path = parse_path(
            path_pattern,
            date=var_ds.time[0],
            time_resolution=time_res,
            var_name=list(var_ds.variables.keys())[0],
        )
        if self.master:
            print(f"\tWriting {netcdf_path}", flush=True)
            sys.stdout.flush()

        # Making directory
        if not os.path.exists(os.path.dirname(netcdf_path)):
            if self.master:
                os.makedirs(os.path.dirname(netcdf_path), exist_ok=True)
        # Writing NetCDF
        # NES uses variables[name]['dtype'] when creating NetCDF variables.
        # Synchronize arrays and dtype metadata, including pass-through datasets.
        self.apply_data_type(var_ds)
        var_ds.to_netcdf(
            netcdf_path,
            compression_level=self.compression_level,
            serial=not self.parallel_write,
            info=False,
            chunking=False,
            nc_type=nc_type,
        )
        return None

    def get_grib2_keys(self):
        grib2_keys = read_csv(self.grib2_keys, index_col="key")
        # grib2_keys = grib2_keys['value'].to_dict()
        return grib2_keys

    def parse_grib2_keys(self, grib2_keys_orig, sim_date, step):
        """

        Parameters
        ----------
        grib2_keys_orig : DataFrame
        sim_date : datetime
        step : int, None

        Returns
        -------

        """
        grib2_keys = grib2_keys_orig["value"].to_dict()

        if "dataTime" in grib2_keys.keys():
            if self.grib2_type == "analysis":
                grib2_keys["dataTime"] = (24 - step) * 100
            if self.grib2_type == "BDRC":
                grib2_keys["dataTime"] = int(sim_date.strftime("%H")) * 100

        if "startStep" in grib2_keys.keys():
            if self.grib2_type == "forecast":
                if grib2_keys['startStep'] in ["-1", -1]:
                    grib2_keys["startStep"] = step - 1
                else:
                    grib2_keys["startStep"] = step

        if "endStep" in grib2_keys.keys():
            if self.grib2_type == "forecast":
                if grib2_keys['endStep'] in ["-1", -1]:
                    grib2_keys["endStep"] = step
                else:
                    grib2_keys["endStep"] = step + 1

        if "dataDate" in grib2_keys.keys():
            if self.grib2_type == "analysis":
                grib2_keys["dataDate"] = (sim_date - timedelta(days=1)).strftime("%Y%m%d")
            else:
                grib2_keys["dataDate"] = sim_date.strftime("%Y%m%d")

        # Data type
        for key, key_info in grib2_keys_orig.iterrows():
            if grib2_keys[key] not in [None, "None", "", "-", np.nan]:
                try:
                    if key_info["dtype"].strip() == "int":
                        grib2_keys[key] = int(float(grib2_keys[key]))
                    elif key_info["dtype"].strip() == "float":
                        grib2_keys[key] = float(grib2_keys[key])
                    elif key_info["dtype"].strip() == "str":
                        grib2_keys[key] = str(grib2_keys[key])
                    else:
                        ValueError(f"Data type unknown: {key_info['dtype']}")
                except Exception as e:
                    print(key_info)
                    raise e

        return grib2_keys

    def write_grib2_data(self, var_ds, path_pattern, time_res, extra_keys):
        """
        Write the data in Grib2 format.

        Parameters
        ----------
        var_ds : Nes
            Data to be written
        path_pattern : str
            Sting with the output path as pattern
        time_res : str
            String with the time resolution. hourly, 3hourly, ...
        extra_keys : dict
            Dictionary with the grib2 keys to add or substitute
        """
        # from eccodes import codes_samples_path

        # Grib2 path
        if self.grib2_type == "forecast":
            sim_date = var_ds.get_full_times()[0]
        elif self.grib2_type == "analysis":
            sim_date = var_ds.get_full_times()[-1]
        elif self.grib2_type == "BDRC":
            sim_date = var_ds.get_full_times()[0]
        else:
            raise ValueError("Grib2 type only can be forecast or analysis")

        grib2_path = parse_path(
            path_pattern,
            date=sim_date,
            time_resolution=time_res,
            var_name=list(var_ds.variables.keys())[0],
        )
        grib2_keys = self.get_grib2_keys()
        # # Combine two dictionaries by merging and taking second one as value in conflict
        # grib2_keys = {**grib2_keys, **extra_keys}
        for key, value in extra_keys.items():
            if key in grib2_keys.index:
                grib2_keys.loc[key, "value"] = value
            else:
                grib2_keys.loc[key, "value"] = value
                grib2_keys.loc[key, "dtype"] = "int"

        # Making directory
        dir_path = os.path.dirname(grib2_path)
        if not os.path.exists(dir_path):
            if self.master:
                os.makedirs(os.path.dirname(grib2_path), exist_ok=True)
        self.comm.Barrier()
        # with FileLock(dir_path + '.lock'):
        #     if not os.path.exists(dir_path):
        #         os.makedirs(os.path.dirname(grib2_path))

        # Writing the Grib2 file
        if self.grib2_type in ["forecast", "analysis"]:
            # One file per time step
            for time_step in var_ds.time:
                time_ds = var_ds.sel_time(time_step, inplace=False)
                step = abs(int((time_step - sim_date).total_seconds() // 3600))
                time_grib2_path = grib2_path.replace("<STEP>", str(step).zfill(3))
                time_grib2_keys = self.parse_grib2_keys(grib2_keys, sim_date, step)
                if self.master:
                    print(f"\tWriting {time_grib2_path}", flush=True)
                time_ds.to_grib2(
                    time_grib2_path,
                    grib_keys=time_grib2_keys,
                    grib_template_path=self.grib2_template,
                    lat_flip=True,
                    info=False,
                )
        else:
            # One file per variable with all time steps
            grib2_keys = self.parse_grib2_keys(grib2_keys, sim_date, None)
            var_ds.to_grib2(
                grib2_path,
                grib_keys=grib2_keys,
                grib_template_path=self.grib2_template,
                lat_flip=False,
                info=False,
            )
        return None

    def grib2_month_constraint(self, var_ds, row, st_month=None, end_month=None):
        if st_month is None and end_month is None:
            return var_ds
        # Simulation date
        if self.grib2_type == "forecast":
            sim_month = (var_ds.get_full_times()[0] + timedelta(hours=self.avoid_first_hours)).month
        elif self.grib2_type == "analysis":
            sim_month = (var_ds.get_full_times()[-1] - timedelta(hours=self.avoid_last_hours)).month
        elif self.grib2_type == "BDRC":
            return var_ds
        else:
            raise ValueError("Grib2 type only can be 'forecast', 'analysis' or 'BDRC")

        if st_month <= sim_month <= end_month:
            # With data
            return var_ds
        else:
            # Without data
            for var_name in var_ds.variables.keys():
                var_ds.variables[var_name]["data"][:] = -1
            row["grib2:bitmapPresent"] = "1"
            row["grib2:missingValue"] = "-1"
        return var_ds

    def do_daily_stats(self, var_ds, row):
        st_time = timeit.default_timer()
        if self.master:
            print(f"\t{row['var_name']} {row['daily_stats']} statistic", flush=True)
        if row["daily_stats"].strip() == "last_tstep":
            # Last time step
            time_res = "daily"
            var_ds.last_time_step()
        else:
            statistic = row["daily_stats"].strip().split("_")
            var_ds.daily_statistic(op=statistic[1], type_op=statistic[2])
            if statistic[1] == "mean":
                time_res = "daily_mean"
            elif statistic[1] == "max":
                time_res = "daily_max"
            elif statistic[1] == "min":
                time_res = "daily_min"
            else:
                raise NotImplementedError(f"{row['daily_stats']} is not implemented")
        self.apply_data_type(var_ds)
        self.calc_time += timeit.default_timer() - st_time

        # Writing
        if self.daily_stats_path is not None and row["daily_stats_path"]:
            st_time = timeit.default_timer()
            self.write_netcdf_data(var_ds, self.daily_stats_path, time_res)
            self.writing_time += timeit.default_timer() - st_time
        return var_ds, time_res

    def do_sum_levels(self, var_ds, row, time_res):
        var_ds.sum_axis(axis="Z")
        self.apply_data_type(var_ds)

        # Writing
        if self.sum_levels_path is not None and row["sum_levels_path"]:
            st_time = timeit.default_timer()
            self.write_netcdf_data(var_ds, self.sum_levels_path, time_res)
            self.writing_time += timeit.default_timer() - st_time

        return var_ds

    def do_vertical_interp(self, var_ds, row, time_res, vertical_component, date_aux=None, info=True):
        if vertical_component is None:
            raise RuntimeError("Vertical component cannot be None")
        st_time = timeit.default_timer()
        var_ds = var_ds.interpolate_vertical(
            self.level_list,
            new_src_vertical=vertical_component,
            info=info,
            kind=self.vert_interp_type,
            extrapolate=self.extrapolation_options,
            overwrite=True,
        )
        self.apply_data_type(var_ds)
        self.interp_time += timeit.default_timer() - st_time

        # Vertical interpolation Writing
        if self.vert_interpolated_path is not None and row["vert_interpolated_path"]:
            st_time = timeit.default_timer()
            self.write_netcdf_data(var_ds, self.vert_interpolated_path, time_res)
            self.writing_time += timeit.default_timer() - st_time
        return var_ds

    def do_horiz_interp(self, var_ds, time_res="hourly", info=True, write=True, flux=None, units=None):
        st_time = timeit.default_timer()

        if self.dst_grid_from_file is not None:
            var_ds.close()
            dst_grid = open_netcdf(
                path=self.dst_grid_from_file,
                comm=var_ds.comm,
                info=False,
                balanced=var_ds.balanced,
                parallel_method=var_ds.parallel_method,
                avoid_first_hours=var_ds.hours_start,
                avoid_last_hours=var_ds.hours_end,
                first_level=var_ds.first_level,
                last_level=var_ds.last_level,
            )
            dst_grid.time = var_ds.time
            dst_grid._time = var_ds.get_full_times()
            dst_grid.lev = var_ds.lev
            dst_grid._lev = var_ds.get_full_levels()
            dst_grid.set_communicator(var_ds.comm)

        else:
            if self.dst_grid_type == "lat_lon":
                dst_grid = create_nes(
                    comm=var_ds.comm,
                    info=False,
                    projection="regular",
                    balanced=var_ds.balanced,
                    parallel_method=var_ds.parallel_method,
                    times=var_ds.get_full_times(),
                    avoid_first_hours=var_ds.hours_start,
                    avoid_last_hours=var_ds.hours_end,
                    first_level=var_ds.first_level,
                    last_level=var_ds.last_level,
                    lat_orig=self.lat_orig,
                    lon_orig=self.lon_orig,
                    inc_lat=self.inc_lat,
                    inc_lon=self.inc_lon,
                    n_lat=self.n_lat,
                    n_lon=self.n_lon,
                )
            elif self.dst_grid_type == "rotated":
                dst_grid = create_nes(
                    comm=var_ds.comm,
                    info=False,
                    projection="rotated",
                    balanced=var_ds.balanced,
                    parallel_method=var_ds.parallel_method,
                    times=var_ds.get_full_times(),
                    avoid_first_hours=var_ds.hours_start,
                    avoid_last_hours=var_ds.hours_end,
                    first_level=var_ds.first_level,
                    last_level=var_ds.last_level,
                    centre_lat=self.centre_lat,
                    centre_lon=self.centre_lon,
                    west_boundary=self.west_boundary,
                    south_boundary=self.south_boundary,
                    inc_rlat=self.inc_rlat,
                    inc_rlon=self.inc_rlon,
                )
            elif self.dst_grid_type == "lcc":
                dst_grid = create_nes(
                    comm=var_ds.comm,
                    info=False,
                    projection="lcc",
                    lat_1=self.lat_1,
                    lat_2=self.lat_2,
                    lon_0=self.lon_0,
                    lat_0=self.lat_0,
                    nx=self.nx,
                    ny=self.ny,
                    inc_x=self.inc_x,
                    inc_y=self.inc_y,
                    x_0=self.x_0,
                    y_0=self.y_0,
                )
            elif self.dst_grid_type == "mercator":
                dst_grid = create_nes(
                    comm=var_ds.comm,
                    info=False,
                    projection="mercator",
                    lat_ts=self.lat_ts,
                    lon_0=self.lon_0,
                    nx=self.nx,
                    ny=self.ny,
                    inc_x=self.inc_x,
                    inc_y=self.inc_y,
                    x_0=self.x_0,
                    y_0=self.y_0,
                )
            elif self.dst_grid_type == "global":
                dst_grid = create_nes(
                    comm=var_ds.comm,
                    info=False,
                    projection="global",
                    inc_lat=self.inc_lat,
                    inc_lon=self.inc_lon,
                )
            else:
                raise NotImplementedError(self.dst_grid_type)

        if flux is None:
            if self.horiz_interp_type == "Conservative":
                flux = "m-2" in units or "m2" in units
            else:
                flux = False

        var_ds = var_ds.interpolate_horizontal(
            dst_grid,
            weight_matrix_path=self.weight_matrix_path,
            info=info,
            kind=self.horiz_interp_type,
            n_neighbours=self.num_nearest_neighbours,
            flux=flux,
        )
        self.apply_data_type(var_ds)

        self.interp_time += timeit.default_timer() - st_time

        # Horizontal interpolation Writing
        if write and self.horiz_interpolated_path is not None:
            st_time = timeit.default_timer()
            self.write_netcdf_data(var_ds, self.horiz_interpolated_path, time_res)
            self.writing_time += timeit.default_timer() - st_time
        return var_ds
