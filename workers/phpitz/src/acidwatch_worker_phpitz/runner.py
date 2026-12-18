import asyncio
import os
import tempfile
from pathlib import Path
from typing import Any

from .parsing import parse_output

DATAFILES = Path(os.environ.get("PHPITZ_DATAFILES", "/opt/phpitz/datafiles"))
EXECUTABLE = os.environ.get("PHPITZ_EXECUTABLE", "CO2Transport")

COMPONENTS = [
    "CO2",
    "H2O",
    "N2",
    "O2",
    "H2S",
    "NO",
    "NO2",
    "SO2",
    "H2SO4",
    "HNO3",
    "S8",
    "NH3",
    "N2O",
    "N2O4",
    "NH4HSO4",
    "HCHO",
    "CH3CHO",
    "CH3COCH3",
    "HCOOH",
    "CH3COOH",
]

HEADER = [5, 0, 0]
FOOTER = [1]


def render_input(
    concentrations: dict[str, float],
    temperature: float,
    pressure: float,
    reactive: bool,
    solubility: bool,
    cond_factor: float,
) -> str:
    amounts = {name: 0.0 for name in COMPONENTS}
    amounts.update({key.upper(): value for key, value in concentrations.items()})
    amounts["CO2"] = 1e6 - sum(v for k, v in amounts.items() if k != "CO2")

    lines = [
        *HEADER,
        int(reactive),
        int(solubility),
        *[0, 1, 1, 12, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1],
        f"{pressure}           {temperature}",
        *amounts.values(),
        *FOOTER,
        cond_factor,
    ]
    return "".join(f" {line}\n" for line in lines)


async def run_phpitz(
    concentrations: dict[str, float],
    temperature: float,
    pressure: float,
    reactive: bool = True,
    solubility: bool = True,
    cond_factor: float = 1,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Run CO2Transport in an isolated copy of the datafiles.

    The program reads ../datafiles/ relative to its working directory, so each
    run gets its own datafiles folder with only CalcInput.dat overwritten.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        datafiles = root / "datafiles"
        workdir = root / "work"
        datafiles.mkdir()
        workdir.mkdir()
        for path in DATAFILES.iterdir():
            (datafiles / path.name).symlink_to(path)
        calc_input = datafiles / "CalcInput.dat"
        calc_input.unlink(missing_ok=True)
        calc_input.write_text(
            render_input(
                concentrations,
                temperature,
                pressure,
                reactive,
                solubility,
                cond_factor,
            )
        )

        proc = await asyncio.create_subprocess_exec(
            EXECUTABLE,
            cwd=workdir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise RuntimeError(f"{EXECUTABLE} did not finish within {timeout}s")

    if proc.returncode != 0:
        raise RuntimeError(
            f"{EXECUTABLE} exited with code {proc.returncode}: "
            f"{stderr.decode(errors='replace')}"
        )
    return parse_output(stdout.decode(errors="replace"))
