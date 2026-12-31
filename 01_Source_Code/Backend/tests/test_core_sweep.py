"""C5: the deadline sweep can be run from the command line, so alerts do not depend on somebody pressing a button."""
from io import StringIO

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_the_sweep_command_runs_once():
    out = StringIO()
    call_command("run_sla_checks", stdout=out)
    assert "'checked'" in out.getvalue()
