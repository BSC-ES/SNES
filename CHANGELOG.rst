============
CHANGELOG
============

.. start-here

1.1.13
============
* Release date: 2026/12/02
* Changes and new features:

  * Added a GitLab CI job to publish a curated GitHub mirror and create GitHub
    Releases for protected version tags on ``production``.
  * Added ``CITATION.cff`` with SNES citation metadata, its Concept DOI and the
    reference to NES; updated the README with public GitHub links and citation
    guidance.
  * Added the Apache License 2.0 and completed package metadata in ``setup.py``.
  * Removed obsolete Codacy and Prospector configurations, the legacy test runner and an outdated Nord3v2 Jupyter launcher.

1.1.12
============
* Release date: 2026/11/03
* Changes and new features:

  * GRIB2 endStep to None to use the default behaviour and "-1" to subtract one unit on time to the default value.

1.1.11
============
* Release date: 2026/10/23
* Changes and new features:

  * Added ``data_type=None`` and empty values to preserve native variable types without forced conversions.
    The default remains ``float32`` in all SNES commands.
  * Applied explicit data types to ES archive and interpolation inputs, including pass-through workflows,
    and to level summation results.
  * Synchronized variable arrays and dtype metadata before NetCDF output so the NES writer uses the intended type.
    Native mode retains the resulting array type after NumPy/NES operations.
  * Updated configuration examples and wiki documentation, including the CAMS_RA writer exception:
    this format always stores float32 data independently of ``data_type``.
  * Added regression tests for explicit and native types, parser defaults and output dtype metadata.

1.1.10
============
* Release date: 2026/10/19
* Changes and new features:

  * GRIB2 startStep "-1" to subtract one unit on time to the default value.

1.1.9
============
* Release date: 2026/07/13
* Changes and new features:

  * automatic set of GRIB2 dateTime value for BDRC case

1.1.8
============
* Release date: 2026/03/19
* Changes and new features:

  * Aborting with error code 1 if there is some configuration wrong.

1.1.7
============
* Release date: 2026/03/05
* Changes and new features:

  * Solved issue with calculation of column gases (`#43 <https://gitlab.earth.bsc.es/es/SNES/-/issues/43>`)

1.1.6
============

* Release date: 2025/04/25
* Changes and new features:

  * Solved horizontal + vertical interpolation error (`#46 <https://earth.bsc.es/gitlab/es/SNES/-/issues/46>`_)
  * Added detection for additional flux units: m2 and m-2
  * New option to set the flux column manually
  * Implemented LCC, global and mercator projections 
  * Update to NES v1.1.9
  * Strip boolean CSV values before casting from string to bool.

1.1.4
============

* Release date: 2024/05/31
* Changes and new features:

  * Update to NESv1.1.4 (see `NESv1.1.4 release notes <https://earth.bsc.es/gitlab/es/NES/-/releases/v1.1.4>`_)

1.1.2
============

* Release date: 2023/06/22
* Changes and new features:

  * Post-process daily outputs (`#39 <https://earth.bsc.es/gitlab/es/SNES/-/issues/39>`_).

1.1.1
============

* Release date: 2023/03/30
* Changes and new features:

  * Bugfix related with the usage of NES 1.1.1 for the time steps metadata
  * NES update to v1.1.1 (see `NESv1.1.1 release notes <https://earth.bsc.es/gitlab/es/NES/-/releases/v1.1.1>`_)

+---------------------------------------------+--------------------------------------------------------------+----------------------------------------------------------------------------------------------------+--------------+-------------+
| Component                                   | Tag/Branch                                                   | Commit                                                                                             | Commit date  | Update date |
+=============================================+==============================================================+====================================================================================================+==============+=============+
| `NES <https://earth.bsc.es/gitlab/es/NES>`_ | `v1.1.1 <https://earth.bsc.es/gitlab/es/NES/-/tags/v1.1.1>`_ | `15e9dac6 <https://earth.bsc.es/gitlab/es/NES/-/commit/15e9dac6867989891d3d3a6aef9e87921b786875>`_ | 2023/04/29   | 2023/04/30  |
+---------------------------------------------+--------------------------------------------------------------+----------------------------------------------------------------------------------------------------+--------------+-------------+


1.1.0
============

* Release date: 2023/03/02
* Changes and new features:

  * Correct way to use `level.positive` NetCDF metadata.
  * Added sum_levels new options in the CSV.
  * Added NES conservative horizontal interpolation.
  * NES update to v1.1.0 (see `NESv1.1.0 release notes <https://earth.bsc.es/gitlab/es/NES/-/releases/v1.1.0>`_)

+---------------------------------------------+--------------------------------------------------------------+----------------------------------------------------------------------------------------------------+--------------+-------------+
| Component                                   | Tag/Branch                                                   | Commit                                                                                             | Commit date  | Update date |
+=============================================+==============================================================+====================================================================================================+==============+=============+
| `NES <https://earth.bsc.es/gitlab/es/NES>`_ | `v1.1.0 <https://earth.bsc.es/gitlab/es/NES/-/tags/v1.1.0>`_ | `6459d2a5 <https://earth.bsc.es/gitlab/es/NES/-/commit/6459d2a538d4c1968cabbebdafa7a07005d9397f>`_ | 2023/03/02   | 2023/03/02  |
+---------------------------------------------+--------------------------------------------------------------+----------------------------------------------------------------------------------------------------+--------------+-------------+


1.0.0
============
* Release date: 2022/11/12
* Changes and new features:

  * First beta release
  * Variable result expressed as formula from original file variables
  * Selection of some vertical levels
  * Added attributes from CSV file columns
  * Daily statistics
  * Vertical interpolation
  * Horizontal interpolation
  * Order selection
  * Grib2 format
  * Date loop (from **start_date** to **end_date**)
  * Read from already formatted files (esarchive)
  * CAMS_RA output_format
