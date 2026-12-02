#!/usr/bin/env python
from snes.config.Config import Config, none_or_str


class ConfigMonarch(Config):
    """
    Configuration arguments class.
    """

    def read_input_arguments(self):
        super(ConfigMonarch, self).read_input_arguments()

        self.p.add_argument(
            "--fill_first_hour_from",
            required=False,
            type=none_or_str,
            default=None,
            help="Indicates where to take the data to fill the first hour. None if it is not needed."
            + " ['original_file', 'reduced_path', 'final_path', '/absolute/path/as/final_path']",
        )
        self.p.add_argument(
            "--fill_first_hour_days_backward",
            required=False,
            type=int,
            default=3,
            help="Indicates how many retrials over days you want to look for to fill_first_hour.",
        )
        return None

    def __init__(self, conf_path=None):
        super(ConfigMonarch, self).__init__(conf_path)
