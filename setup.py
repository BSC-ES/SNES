#!/usr/bin/env python

import re
from setuptools import find_packages
from setuptools import setup


# Get the version number from the relevant file
def get_version():
    with open("snes/__init__.py", "r") as f:
        content = f.read()
    version_match = re.search(r"^__version__ = ['\"]([^'\"]*)['\"]", content, re.M)
    if version_match:
        return version_match.group(1)
    raise RuntimeError("Unable to find version string.")


version = get_version()

# Read description from README.rst
with open("README.rst", "r") as f:
    long_description = f.read()

# Read dependencies from requirements.txt
with open("requirements.txt", "r") as f:
    requirements = [
        line.strip() for line in f if line.strip() and not line.startswith("#")
    ]

setup(
    name="SNES",
    license="Apache-2.0",
    license_files=["LICENSE"],
    # platforms=['GNU/Linux Debian'],
    version=version,
    description="SNES: Standard NES post-procES",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Carles Tena, BSC-CNS",
    author_email="carles.tena@bsc.es",
    url="https://earth.bsc.es/gitlab/es/SNES",
    keywords=["Python", "post-GIS", "GIS"],
    install_requires=requirements,
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3.7",
        "License :: OSI Approved :: Apache Software License",
        "Operating System :: OS Independent",
        "Topic :: Scientific/Engineering :: Atmospheric Science",
    ],
    package_data={
        "": [
            "README.rst",
            "CHANGELOG.rst",
            "LICENSE",
        ]
    },
    entry_points={
        "console_scripts": [
            "snes_monarch = snes.snes_monarch:run",
            "snes_interp = snes.snes_interpolation:run",
            "snes_esarchive = snes.snes_esarchive:run",
        ],
    },
)
