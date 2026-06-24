"""Utilities to submit PBS scripts and inspect submitted jobs."""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Job:
    """PBS job submitted through qsub.

    Parameters
    ----------
    id
        Full PBS job ID returned by qsub.
    """

    id: str

    @property
    def number(self) -> str:
        """Return the numeric part of the PBS job ID.

        Returns
        -------
        str
            The part of the job ID before the first dot.
        """
        return self.id.split('.', 1)[0]

    @property
    def job_number(self) -> str:
        """Return the numeric part of the PBS job ID.

        Returns
        -------
        str
            Alias for :attr:`number`.
        """
        return self.number

    def __str__(self) -> str:
        """Return a short human-readable job label.

        Returns
        -------
        str
            Job label containing the numeric job ID.
        """
        return f'Job #{self.number}'

    def __repr__(self) -> str:
        """Return a short representation of the job.

        Returns
        -------
        str
            Job label containing the numeric job ID.
        """
        return str(self)

    def _qstat(self, *, history: bool = False) -> subprocess.CompletedProcess[str]:
        command = ['qstat']
        if history:
            command.append('-x')
        command += ['-f', self.id]
        return subprocess.run(command, capture_output=True, text=True)

    def qstat(self, *, history: bool = False) -> str:
        """Run qstat for this job and return the output text.

        Parameters
        ----------
        history
            Whether to request historical job information with ``qstat -x``.

        Returns
        -------
        str
            The qstat standard output text for a successful command, or standard
            error text if qstat fails.
        """
        result = self._qstat(history=history)
        if result.returncode != 0:
            stderr = result.stderr.strip()
            if stderr:
                return stderr
        return result.stdout

    def _qstat_attribute(self, name: str, *, history: bool = False) -> str | None:
        result = self._qstat(history=history)

        if result.returncode != 0:
            stderr = result.stderr.strip()
            if 'Job has finished' in stderr:
                return None
            if 'Unknown Job Id' in stderr or 'Unknown Job Identifier' in stderr:
                return None
            raise RuntimeError(f'qstat failed: {stderr}')

        prefix = f'{name} = '
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith(prefix):
                return line.split('=', 1)[1].strip()

        return None

    def status(self) -> str | None:
        """Return the PBS job state.

        Returns
        -------
        str | None
            The PBS job state, or ``None`` when qstat no longer knows the job.
        """
        state = self._qstat_attribute('job_state')
        if state is not None:
            return state

        return self._qstat_attribute('job_state', history=True)

    def exit_code(self) -> int | None:
        """Return the PBS exit code.

        Returns
        -------
        int | None
            The historical PBS ``Exit_status``, or ``None`` if it is unavailable.
        """
        exit_status = self._qstat_attribute('Exit_status', history=True)
        if exit_status is None:
            return None
        return int(exit_status)

    def wait(
        self,
        polling_rate: float = 10,
        timeout: float | None = None,
        *,
        terminal_states: set[str] | None = None,
    ) -> str:
        """Wait until the PBS job reaches a terminal state.

        Parameters
        ----------
        polling_rate
            Seconds between qstat checks.
        timeout
            Maximum seconds to wait. ``None`` means no timeout.
        terminal_states
            PBS states that count as completion. Defaults to ``{'F'}``.

        Returns
        -------
        str
            Final PBS state. If the job disappears from qstat after being seen,
            returns ``'F'``.
        """
        if polling_rate <= 0:
            raise ValueError('polling_rate must be positive')
        if timeout is not None and timeout < 0:
            raise ValueError('timeout must be non-negative')
        if terminal_states is None:
            terminal_states = {'F'}

        start_time = time.monotonic()
        job_was_seen = False

        while True:
            state = self.status()

            if state is None and job_was_seen:
                return 'F'
            if state in terminal_states:
                return state
            if state is not None:
                job_was_seen = True

            elapsed = time.monotonic() - start_time
            if timeout is not None and elapsed >= timeout:
                raise TimeoutError(f'{self} did not finish within {timeout} seconds')

            sleep_time = polling_rate
            if timeout is not None:
                sleep_time = min(sleep_time, timeout - elapsed)
            time.sleep(sleep_time)


def retrieve_qsub_job_id(output: str) -> str:
    """Retrieve the PBS job ID from qsub output.

    Parameters
    ----------
    output
        The standard output text returned by qsub.

    Returns
    -------
    str
        The full PBS job ID.
    """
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
    ensure_completion: bool = False,
    completion_retries: int = 5,
    wait_kwargs: dict[str, Any] | None = None,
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
    ensure_completion
        Whether to wait for successful completion and resubmit failed jobs.
    completion_retries
        Maximum number of failed completions to resubmit before raising an error.
    wait_kwargs
        Keyword arguments passed to :meth:`Job.wait` when ``ensure_completion`` is true.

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

    print(f'Running: {" ".join(qsub_command)}', flush=True)
    result = subprocess.run(qsub_command, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f'qsub failed: {result.stderr.strip()}')

    job = Job(retrieve_qsub_job_id(result.stdout))
    print(f'Submitted {job}')

    if ensure_completion:
        if completion_retries < 0:
            raise ValueError('completion_retries must be non-negative')
        return _ensure_completion(qsub_command, job, completion_retries, wait_kwargs)

    return job


def _ensure_completion(
    qsub_command: list[str],
    job: Job,
    completion_retries: int,
    wait_kwargs: dict[str, Any] | None,
) -> Job:
    if wait_kwargs is None:
        wait_kwargs = {}

    attempts_remaining = completion_retries

    while True:
        final_state = job.wait(**wait_kwargs)
        exit_code = job.exit_code()

        if final_state == 'F' and exit_code == 0:
            print(f'{job} successfully finished')
            return job

        if attempts_remaining == 0:
            raise RuntimeError(f'{job} finished with state {final_state} and exit_code {exit_code}')

        print(
            f'{job} finished with state {final_state} and exit_code {exit_code}; '
            f'resubmitting, {attempts_remaining} retries remaining',
            flush=True,
        )
        job = Job(retrieve_qsub_job_id(subprocess.check_output(qsub_command, stderr=subprocess.DEVNULL).decode()))
        print(f'Submitted {job}')
        attempts_remaining -= 1


submit_job = submit_script
