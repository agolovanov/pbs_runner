import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Job:
    id: str

    @property
    def number(self) -> str:
        return self.id.split('.', 1)[0]

    @property
    def job_number(self) -> str:
        return self.number

    def __str__(self) -> str:
        return f'Job #{self.number}'

    def __repr__(self) -> str:
        return str(self)


def retrieve_qsub_job_id(output: str) -> str:
    job_id = output.strip()
    if not job_id:
        raise ValueError(f'No PBS job ID found in qsub output [{output}]')
    return job_id


def _format_variables(variables: dict[str, Any]) -> str:
    if not variables:
        raise ValueError('variables must not be empty')

    entries = []
    for key, value in variables.items():
        if not key or '=' in key or ',' in key:
            raise ValueError(f'Invalid PBS variable name [{key}]')
        entries.append(f'{key}={value}')
    return ','.join(entries)


def _format_resource(name: str, value: Any) -> str:
    if not name:
        raise ValueError('Resource name must not be empty')
    return f'{name}={value}'


def submit_script(
    script: str | Path,
    *,
    job_name: str | None = None,
    queue: str | None = None,
    select: str | int | None = None,
    walltime: str | None = None,
    output_file: str | Path | None = None,
    variables: dict[str, Any] | None = None,
    resources: dict[str, Any] | None = None,
    qsub_args: list[str] | None = None,
) -> Job:
    """Submit an existing PBS script with optional qsub overrides.

    Parameters
    ----------
    script
        Path to the PBS script submitted as the final qsub argument.
    job_name
        Job name passed with ``qsub -N``.
    queue
        Queue name passed with ``qsub -q``.
    select
        Convenience alias for ``qsub -l select=...``.
    walltime
        Convenience alias for ``qsub -l walltime=...``.
    output_file
        Output path passed with ``qsub -o``.
    variables
        Variables passed with ``qsub -v KEY=VALUE,...``.
    resources
        Additional PBS resources passed as repeated ``qsub -l name=value``.
    qsub_args
        Extra raw qsub arguments inserted before the script path.

    Returns
    -------
    Job
        The submitted PBS job.
    """
    qsub_command = ['qsub']

    if job_name is not None:
        qsub_command += ['-N', str(job_name)]
    if queue is not None:
        qsub_command += ['-q', str(queue)]
    if resources is None:
        resources = {}
    else:
        resources = dict(resources)

    if select is not None:
        if 'select' in resources:
            raise ValueError("Use either select= or resources['select'], not both")
        resources['select'] = select
    if walltime is not None:
        if 'walltime' in resources:
            raise ValueError("Use either walltime= or resources['walltime'], not both")
        resources['walltime'] = walltime
    if output_file is not None:
        qsub_command += ['-o', str(output_file)]
    if variables is not None:
        qsub_command += ['-v', _format_variables(variables)]

    for resource_name, resource_value in resources.items():
        qsub_command += ['-l', _format_resource(resource_name, resource_value)]

    if qsub_args is not None:
        qsub_command += [str(arg) for arg in qsub_args]

    qsub_command.append(str(script))

    print(f"Running: {' '.join(qsub_command)}", flush=True)
    result = subprocess.run(qsub_command, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f'qsub failed: {result.stderr.strip()}')

    job = Job(retrieve_qsub_job_id(result.stdout))
    print(f'Submitted {job}')
    return job
