#!/usr/bin/env python

import sys
from datetime import datetime
import calendar
from warnings import warn
from configargparse import ArgParser
from snes import __version__


class Config(ArgParser):
    """
    Configuration arguments class.
    """

    def __init__(self, conf_path=None):
        super(Config, self).__init__()
        self.conf_path = conf_path
        self.p = ArgParser()
        self.read_arguments()
        self.arguments = self.parse_arguments()

    def read_common_arguments(self):
        self.p.add_argument(
            "-c",
            "--my-config",
            required=False,
            is_config_file=True,
            default=self.conf_path,
            help="Path to the configuration file.",
        )
        self.p.add_argument(
            "--version", "-V", action="version", version="%(prog)s " + __version__
        )
        # ==============================================================================================================
        #
        #                                                 DEVELOPMENT
        #
        # ==============================================================================================================
        self.p.add_argument(
            "--time_info_path",
            required=False,
            type=str,
            default=None,
            help="Path to the csv that will contain the time information",
        )
        self.p.add_argument(
            "--split_method",
            required=False,
            type=str,
            default="default",
            choices=["default", "serial", "balanced"],
            help="Method to split the variables.",
        )
        self.p.add_argument(
            "--nes_method",
            required=False,
            type=str,
            default="Y",
            choices=["X", "Y", "T"],
            help="NES parallel method to be read/write through the selected axis.",
        )
        # ==============================================================================================================
        #
        #                                                 GENERAL
        #
        # ==============================================================================================================
        self.p.add_argument(
            "--order",
            required=False,
            type=str,
            default="vert_interp, horiz_interp, daily_stats",
            help="Steps of the workflow put in order. "
            + "Valid options: 'daily_stats', 'vert_interp', 'horiz_interp', 'sum_levels'",
        )
        self.p.add_argument(
            "--data_type",
            required=False,
            type=none_or_str,
            default="float32",
            choices=[None, "float32", "float64"],
            help="Data variable type: float32, float64, or None/empty to preserve native types. "
            + "CAMS_RA always writes float32.",
        )

    def read_input_arguments(self):
        self.p.add_argument(
            "--original_file",
            required=True,
            type=str,
            help="Path to the MONARCH original file",
        )

        self.p.add_argument(
            "--start_date",
            required=False,
            type=none_or_str,
            default=None,
            help="Starting date. This date will be substitute in the 'original_file' pattern but if "
            + "it is not set will be considered a single original file.",
        )
        self.p.add_argument(
            "--end_date",
            required=False,
            type=none_or_str,
            default=None,
            help="Ending date. If it is not set will be considered same as start_date.",
        )
        self.p.add_argument(
            "--chunk_size",
            required=False,
            type=str,
            default="day",
            choices=["day", "daily", "month", "monthly", "year", "yearly"],
            help="Chunk size between dates from original file.",
        )

        self.p.add_argument(
            "--avoid_first_hours",
            required=False,
            type=int,
            default=0,
            help="Number of hours to avoid from first time steps.",
        )
        self.p.add_argument(
            "--avoid_last_hours",
            required=False,
            type=int,
            default=0,
            help="Number of hours to avoid from last time steps.",
        )

        return None

    def read_reduce_arguments(self):
        # ==============================================================================================================
        #
        #                                                 Reduce
        #
        # ==============================================================================================================
        self.p.add_argument(
            "--csv_path",
            required=True,
            type=str,
            help="Path to the csv that contains all the variables info.",
        )
        self.p.add_argument(
            "--reduced_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the reduced outputs.",
        )
        self.p.add_argument(
            "--daily_stats_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the daily statistics outputs (if needed).",
        )
        self.p.add_argument(
            "--sum_levels_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the sum_level step outputs (if needed).",
        )
        return None

    def read_vertical_interpolation_arguments(self):
        # ==============================================================================================================
        #
        #                                          VERTICAL INTERPOLATION
        #
        # ==============================================================================================================
        self.p.add_argument(
            "--vert_interp_type",
            required=False,
            type=str,
            default="linear",
            help="Vertical interpolation method.",
        )
        self.p.add_argument(
            "--vertical_coordinate",
            required=False,
            type=none_or_str,
            default=None,
            help="Vertical coordinate variable name from the MONARCH original file.",
        )
        self.p.add_argument(
            "--level_list",
            required=False,
            type=none_or_str,
            default=None,
            help="New vertical level list.",
        )
        self.p.add_argument(
            "--vert_interpolated_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the vertically interpolated outputs",
        )
        self.p.add_argument(
            "--extrapolation_top",
            required=False,
            type=parse_extrapolation_options,
            default="False",
            help="Extrapolation option for the values that are above the upper vertical level."
            + "\n4 options:"
            + "\n\t1. Do extrapolation: True"
            + "\n\t2. (DEFAULT) Use top/down values: False"
            + "\n\t3. Do nothing: None (put NaNs)"
            + "\n\t4. Use a number: -999, 0, or any other kind of numerical value",
        )
        self.p.add_argument(
            "--extrapolation_bottom",
            required=False,
            type=parse_extrapolation_options,
            default="False",
            help="Extrapolation option for the values that are below the lower vertical level."
            + "\n4 options:"
            + "\n\t1. Do extrapolation: True"
            + "\n\t2. (DEFAULT) Use top/down values: False"
            + "\n\t3. Do nothing: None (put NaNs)"
            + "\n\t4. Use a number: -999, 0, or any other kind of numerical value",
        )
        return None

    def read_horizontal_interpolation_arguments(self):
        # ==============================================================================================================
        #
        #                                          HORIZONTAL INTERPOLATION
        #
        # ==============================================================================================================

        self.p.add_argument(
            "--horiz_interpolated_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the horizontally interpolated outputs.",
        )
        self.p.add_argument(
            "--horiz_interp_type",
            required=False,
            type=str,
            default="NearestNeighbours",
            choices=["NearestNeighbours", "Conservative"],
            help="Horizontal interpolation method.",
        )
        self.p.add_argument(
            "--num_nearest_neighbours",
            required=False,
            type=int,
            default=4,
            help="Number of nearest neighbours to take into account.",
        )
        self.p.add_argument(
            "--weight_matrix_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to the weight matrix. If it doesn't exists will be created",
        )
        self.p.add_argument(
            "--erase_weight_matrix",
            required=False,
            type=str,
            default="False",
            help="Indicates if you want to erase pre-existent weight matrix.",
        )

        self.p.add_argument(
            "--dst_grid_from_file",
            required=False,
            type=none_or_str,
            default=None,
            help="File where take the projection of the destination grid.",
        )
        self.p.add_argument(
            "--dst_grid_type",
            required=False,
            type=normalize_grid_type,
            default=None,
            choices=[
                "lat_lon",
                "lat-lon",
                "regular",
                "regular_ll",
                "rotated",
                "rotatedpole",
                "rotated-pole",
                "lcc",
                "lambert",
                "Lambert",
                "lambert-conformal-conic",
                "LCC",
                "mercator",
                "Mercator",
                "global",
                "Global",
            ],
            help="Projection of the destination grid.",
        )

        # if dst_grid_type is 'rotated'
        self.p.add_argument(
            "--centre_lat",
            required=False,
            type=float,
            default=None,
            help="Central geographic latitude of grid (non-rotated degrees). "
            + "Corresponds to the TPH0D parameter in NMMB-MONARCH.",
        )
        self.p.add_argument(
            "--centre_lon",
            required=False,
            type=float,
            default=None,
            help="Central geographic longitude of grid (non-rotated degrees, positive east). "
            + "Corresponds to the TLM0D parameter in NMMB-MONARCH.",
        )
        self.p.add_argument(
            "--west_boundary",
            required=False,
            type=float,
            default=None,
            help="Grid's western boundary from center point (rotated degrees). "
            + "Corresponds to the WBD parameter in NMMB-MONARCH.",
        )
        self.p.add_argument(
            "--south_boundary",
            required=False,
            type=float,
            default=None,
            help="Grid's southern boundary from center point (rotated degrees). "
            + "Corresponds to the SBD parameter in NMMB-MONARCH.",
        )
        self.p.add_argument(
            "--inc_rlat",
            required=False,
            type=float,
            default=None,
            help="Latitudinal grid resolution (rotated degrees). "
            + "Corresponds to the DPHD parameter in NMMB-MONARCH.",
        )
        self.p.add_argument(
            "--inc_rlon",
            required=False,
            type=float,
            default=None,
            help="Longitudinal grid resolution (rotated degrees). "
            + "Corresponds to the DLMD parameter  in NMMB-MONARCH.",
        )

        # if dst_grid_type is 'lat_lon'
        self.p.add_argument(
            "--lat_orig",
            required=False,
            type=float,
            default=None,
            help="Latitude of the corner of the first cell.",
        )
        self.p.add_argument(
            "--lon_orig",
            required=False,
            type=float,
            default=None,
            help="Longitude of the corner of the first cell.",
        )
        self.p.add_argument(
            "--n_lat",
            required=False,
            type=int,
            default=None,
            help="Number of latitude elements.",
        )
        self.p.add_argument(
            "--n_lon",
            required=False,
            type=int,
            default=None,
            help="Number of longitude elements.",
        )

        # if dst_grid_type is 'lat_lon' or Global options
        self.p.add_argument(
            "--inc_lat",
            required=False,
            type=float,
            default=None,
            help="Latitude grid resolution.",
        )
        self.p.add_argument(
            "--inc_lon",
            required=False,
            type=float,
            default=None,
            help="Longitude grid resolution.",
        )

        # Lambert conformal conic options
        self.p.add_argument(
            "--lat_1",
            required=False,
            type=float,
            default=None,
            help="Standard parallel 1 (in deg). "
            + "Corresponds to the P_ALP parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--lat_2",
            required=False,
            type=float,
            default=None,
            help="Standard parallel 2 (in deg). "
            + "Corresponds to the P_BET parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--lat_0",
            required=False,
            type=float,
            default=None,
            help="Latitude of the origin of the projection (degrees). "
            + "Corresponds to the Y_CENT parameter of the GRIDDESC file.",
        )

        # Mercator options
        self.p.add_argument(
            "--lat_ts",
            required=False,
            type=float,
            default=None,
            help="Standard parallel 1 (in deg). "
            + "Corresponds to the P_ALP parameter of the GRIDDESC file.",
        )  # TODO: Check if correct

        # Lambert conformal conic and Mercator options
        self.p.add_argument(
            "--lon_0",
            required=False,
            type=float,
            default=None,
            help="Longitude of the central meridian (degrees). "
            + "Corresponds to the P_GAM parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--nx",
            required=False,
            type=int,
            default=None,
            help="Number of grid columns. Corresponds to the NCOLS parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--ny",
            required=False,
            type=int,
            default=None,
            help="Number of grid rows. Corresponds to the NROWS parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--inc_x",
            required=False,
            type=float,
            default=None,
            help="X-coordinate cell dimension (meters). "
            + "Corresponds to the XCELL parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--inc_y",
            required=False,
            type=float,
            default=None,
            help="Y-coordinate cell dimension (meters). "
            + "Corresponds to the YCELL parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--x_0",
            required=False,
            type=float,
            default=None,
            help="X-coordinate origin of grid (meters). "
            + "Corresponds to the XORIG parameter of the GRIDDESC file.",
        )
        self.p.add_argument(
            "--y_0",
            required=False,
            type=float,
            default=None,
            help="Y-coordinate origin of grid (meters). "
            + "Corresponds to the YORIG parameter of the GRIDDESC file.",
        )

        return None

    def read_outputs_arguments(self):
        self.p.add_argument(
            "--final_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to store the final outputs.",
        )
        self.p.add_argument(
            "--final_format",
            required=False,
            type=str,
            default="netcdf",
            choices=["netcdf", "grib2", "CAMS_RA"],
            help="Final output format.",
        )
        self.p.add_argument(
            "--grib2_type",
            required=False,
            type=none_or_str,
            default=None,
            choices=[None, "forecast", "analysis", "BDRC"],
            help="Type of output grib. (forecast or analysis)",
        )
        self.p.add_argument(
            "--grib2_template",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to the Grib2 template file.",
        )
        self.p.add_argument(
            "--grib2_keys",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to the Grib2 keys file (CSV).",
        )
        self.p.add_argument(
            "--compression_level",
            required=False,
            type=int,
            default=0,
            help="Indicates the level of compression for the NetCDF. "
            + "Integer from 0 (no compression) to 9 (max compression)",
        )
        self.p.add_argument(
            "--parallel_write",
            required=False,
            type=none_or_str,
            default="False",
            help="Indicates if you want to write in parallel or not. "
            + "Parallel is slow but less memory consumption.",
        )

        return None

    def read_arguments(self):
        """
        Reads all the arguments from command line or from the configuration file.

        The value of an argument given by command line has high priority that the one that appear in the
        configuration file.

        Returns
        -------
        arguments : Namespace
            Arguments already parsed.
        """
        self.read_common_arguments()
        self.read_input_arguments()
        self.read_reduce_arguments()
        self.read_vertical_interpolation_arguments()
        self.read_horizontal_interpolation_arguments()
        self.read_outputs_arguments()

        return None

    def parse_arguments(self):
        arguments, unknown = self.p.parse_known_args()
        if len(unknown) > 0:
            warn(f"Unknown parameters: {unknown}")
            sys.stderr.flush()

        arguments.order = parse_list(arguments.order, dtype=str)
        for step in arguments.order:
            if step not in ["daily_stats", "vert_interp", "horiz_interp", "sum_levels"]:
                msg = "ERROR!!! "
                msg += f"The option {step} of the order is not a valid choice. "
                msg += "Use one of these: 'daily_stats', 'vert_interp', 'horiz_interp', 'sum_levels'"
                raise ValueError(msg)

        arguments.parallel_write = parse_bool(str(arguments.parallel_write))
        if arguments.level_list is not None:
            arguments.level_list = parse_list(arguments.level_list, dtype=float)

        arguments.erase_weight_matrix = parse_bool(str(arguments.erase_weight_matrix))
        arguments.start_date = parse_date(str(arguments.start_date))
        arguments.end_date = parse_date(str(arguments.end_date))

        return arguments


def parse_date(str_date):
    """
    Parses the date form string to datetime.

    It accepts several ways to introduce the date:
        YYYYMMDD, YYYY/MM/DD, YYYYMMDDhh, YYYYYMMDD.hh, YYYY/MM/DD_hh:mm:ss, YYYY-MM-DD_hh:mm:ss,
        YYYY/MM/DD hh:mm:ss, YYYY-MM-DD hh:mm:ss, YYYY/MM/DD_hh, YYYY-MM-DD_hh.

    Parameters
    ----------
    str_date : str, None
        Date to the day to simulate in string format.

    Returns
    -------
    date : datetime
        Parsed date
    """
    if str_date in [None, "", "None"]:
        return None

    format_types = [
        "%Y%m%d",
        "%Y%m%d%H",
        "%Y%m%d.%H",
        "%Y/%m/%d_%H:%M:%S",
        "%Y-%m-%d_%H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d_%H",
        "%Y-%m-%d_%H",
        "%Y/%m/%d",
        "%d/%m/%Y",
    ]
    date = None

    for date_format in format_types:
        try:
            date = datetime.strptime(str_date, date_format)
        except ValueError:
            pass

    if date is None:
        print("*** ERROR: The date format is not implemented.")
        print(f"*** Use one of this: {format_types}")
        sys.exit(1)
    return date


def parse_path(
    path,
    date=None,
    domain=None,
    modelname=None,
    member=None,
    expid=None,
    time_resolution=None,
    var_name=None,
):
    """
    Parses path using patterns

    Parameters
    ----------
    path : str
        Path with patterns to parse

    date : datetime, optional
        String to replace the date related patterns (default: None).
        Taking as reference '1986/11/29 11:00':

        '<dateH>' pattern as '1986112911'
        '<YYYYMMDDHH>' pattern as '1986112911'
        '<date>' pattern as '19861129'
        '<YYYYMMDD>' pattern as '19861129'
        '<dateJ>' pattern as '1986333' (Julian day)

    domain : str, optional
        String to replace the pattern '<domain>' (default: None).

    modelname : str, optional
        String to replace the pattern '<model>' (default: None).

    member : str, optional
        String to replace the pattern '<member>' (default: None).

    expid : str, optional
        String to replace the pattern '<exp_id>' (default: None).

    time_resolution : str, optional
        String to replace the pattern '<time_resolution>' (default: None).

    var_name : str, optional
        String to replace the pattern '<var_name>' (default: None).

    Returns
    -------
    path : str
        Parsed path
    """
    if date is not None:
        path = path.replace("<dateH>", date.strftime("%Y%m%d%H"))
        path = path.replace("<YYYYMMDDHH>", date.strftime("%Y%m%d%H"))
        path = path.replace("<date>", date.strftime("%Y%m%d"))
        path = path.replace("<YYYYMMDD>", date.strftime("%Y%m%d"))
        path = path.replace("<dateJ>", date.strftime("%Y%m%j"))
    if domain is not None:
        path = path.replace("<domain>", domain)
    if modelname is not None:
        path = path.replace("<model>", modelname)
    if member is not None:
        path = path.replace("<member>", member)
    if expid is not None:
        path = path.replace("<exp_id>", expid)
        path = path.replace("<expid>", expid)
    if time_resolution is not None:
        path = path.replace("<time_resolution>", time_resolution)
    if var_name is not None:
        path = path.replace("<var_name>", var_name)
        path = path.replace("<VAR_NAME>", var_name)

    return path


def parse_bool(str_bool):
    """
    Parses a string into a bool.

    Parameters
    ----------
    str_bool : str
        Boolean value as string.

        Accepted True values:
            'True', 'true', 'T', 't', 'Yes', 'yes', 'Y', 'y', 'Si', 'si', 'S', 's', '1'

        Accepted False values:
            'False', 'false', 'F', 'f', 'No', 'no', 'N', 'n', '0'

    Returns
    -------
    result : bool
        Parsed bolean
    """
    if str_bool in [
        "True",
        "true",
        "T",
        "t",
        "Yes",
        "yes",
        "Y",
        "y",
        "Si",
        "si",
        "S",
        "s",
        "1",
    ]:
        return True
    elif str_bool in ["False", "false", "F", "f", "No", "no", "N", "n", "0"]:
        return False
    else:
        raise ValueError(f"{str_bool} is not a valid boolean. Use 'True' or 'False'")


def parse_list(string, dtype=str):
    """
    Parses a string into a list

    Parameters
    ----------
    string : str, list
        String to convert into a list
    dtype : datatype, optional
        Data type of each element of the list (default: str)

    Returns
    -------
    values : list
        Parsed list
    """
    import re

    try:
        values = list(map(dtype, re.split(" , |, | ,|,", string)))
    except ValueError:
        values = ["string"]
    return values


def add_months(sourcedate, months):
    """
    To add a month to a date

    https://stackoverflow.com/questions/4130922/how-to-increment-datetime-by-custom-months-in-python-without-using-library

    Parameters
    ----------
    sourcedate : datetime
        Original time stamp
    months : int
        Number of months to add

    Returns
    -------
    datetime
        Time stamp with the months added
    """
    month = sourcedate.month - 1 + months
    year = sourcedate.year + month // 12
    month = month % 12 + 1
    day = min(sourcedate.day, calendar.monthrange(year, month)[1])
    new_date = datetime(
        year=year,
        month=month,
        day=day,
        hour=sourcedate.hour,
        minute=sourcedate.minute,
        second=sourcedate.second,
        microsecond=sourcedate.microsecond,
    )
    return new_date


def none_or_str(value):
    """
    https://stackoverflow.com/questions/48295246/how-to-pass-none-keyword-as-command-line-argument

    Parameters
    ----------
    value

    Returns
    -------

    """
    if value in ["None", "NONE", "", b"NONE", r"NONE", b"None", r"None"]:
        return None
    return value


def parse_extrapolation_options(value):
    if value in [True, "True", "TRUE", "true"]:
        return True
    elif value in [False, "False", "FALSE", "false"]:
        return False
    elif value in [None, "None", "NONE", "none"]:
        return None
    else:
        try:
            return float(value)
        except ValueError:
            raise ValueError(f"Invalid extrapolation option: {value}")


def normalize_grid_type(grid_type):
    """
    Normalizes the grid type to a standard form.

    Parameters
    ----------
    grid_type : str
        Original grid type

    Returns
    -------
    str
        Normalized grid type
    """
    if grid_type in ["lat_lon", "lat-lon", "regular", "regular_ll"]:
        grid_type = "lat_lon"
    elif grid_type in ["rotated", "rotatedpole", "rotated-pole"]:
        grid_type = "rotated"
    elif grid_type in ["lcc", "lambert", "Lambert", "lambert-conformal-conic", "LCC"]:
        grid_type = "lcc"
    elif grid_type in ["mercator", "Mercator"]:
        grid_type = "mercator"
    elif grid_type in ["global", "Global"]:
        grid_type = "global"
    else:
        raise NotImplementedError("Unknown grid type. Use 'lat_lon', 'rotated', 'lcc', 'mercator', or 'global'")
    return grid_type
