#!/usr/bin/env python

from snes.config.Config import none_or_str, parse_list
from snes.config.Config_Esarchive import ConfigEsarchive
from snes import __version__


class ConfigInterpolation(ConfigEsarchive):
    """
    Configuration arguments class.
    """

    def __init__(self, conf_path=None):
        super(ConfigInterpolation, self).__init__(conf_path)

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
            default="balanced",
            choices=["serial", "balanced"],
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
        return None

    def read_reduce_arguments(self):
        # ==============================================================================================================
        #
        #                                                 Reduce
        #
        # ==============================================================================================================
        self.p.add_argument(
            "--csv_path",
            required=False,
            type=none_or_str,
            default=None,
            help="Path to the csv that contains all the variables info. NOT USED in only interpolation",
        )
        self.p.add_argument(
            "--variables_list",
            required=True,
            type=str,
            help="List of variables to interpolate.",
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

    def parse_arguments(self):
        arguments = super(ConfigInterpolation, self).parse_arguments()

        arguments.variables_list = parse_list(arguments.variables_list, dtype=str)
        arguments.reduced_path = None

        return arguments
