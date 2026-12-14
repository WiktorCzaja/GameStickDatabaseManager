# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import sys


def system_environment(overrides=None):

    env = os.environ.copy()

    if sys.platform.startswith("linux"):

        if getattr(sys, "frozen", False):

            original = env.pop("LD_LIBRARY_PATH_ORIG", None)

            if original is not None:
                env["LD_LIBRARY_PATH"] = original
            else:
                env.pop("LD_LIBRARY_PATH", None)

    if overrides is not None:
        env.update(overrides)

    return env
