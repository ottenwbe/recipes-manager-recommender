#!/usr/bin/env python
# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Setup script for recipes-manager-recommender

This script provides backwards compatibility for pip install.
Modern projects should use pyproject.toml instead.
"""

from setuptools import setup, find_packages
import os

# Read the version from pyproject.toml or use a default
VERSION = os.environ.get("VERSION", "0.1.4")

# Read requirements from requirements.txt
with open("requirements.txt", "r") as f:
    REQUIREMENTS = [line.strip() for line in f if line.strip() and not line.startswith("#")]

# Read the long description from README.md
with open("README.md", "r", encoding="utf-8") as f:
    LONG_DESCRIPTION = f.read()

setup(
    name="recipes-manager-recommender",
    version=VERSION,
    description="Recipe recommendation service with OIDC authentication",
    long_description=LONG_DESCRIPTION,
    long_description_content_type="text/markdown",
    author="Beate Ottenwälder",
    author_email="ottenwbe.public@gmail.com",
    license="MIT",
    url="https://github.com/ottenwbe/recipes-manager",
    # Package configuration
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.11",
    # Dependencies
    install_requires=REQUIREMENTS,
    # Additional metadata
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Programming Language :: Python :: 3.15",
        "Framework :: Flask",
        "Typing :: Typed",
    ],
    # Entry points
    entry_points={
        "console_scripts": [
            "recipes-recommender=recipes_recommender.cli:main",
        ],
    },
    # Include non-Python files
    include_package_data=True,
    package_data={
        "": ["*.yml", "*.yaml", "*.json", "*.md"],
    },
)
