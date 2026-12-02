#!/usr/bin/env python

from snes.config.Config import Config


class ConfigEsarchive(Config):
    """
    Configuration arguments class.
    """

    def __init__(self, conf_path=None):
        super(ConfigEsarchive, self).__init__(conf_path)
