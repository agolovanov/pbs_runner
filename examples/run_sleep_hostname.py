#!/usr/bin/env python3
"""Submit the sleep/hostname PBS example."""

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from pbs_runner import submit_script  # noqa: E402


def _parse_args():
    parser = argparse.ArgumentParser(description='Submit the sleep/hostname PBS example.')
    parser.add_argument(
        '--sleep-seconds',
        type=int,
        default=30,
        help='Seconds for the PBS job to sleep. Defaults to 30.',
    )
    parser.add_argument(
        '--queue',
        help='Optional PBS queue override, passed with qsub -q.',
    )
    parser.add_argument(
        '--account',
        help='Optional PBS account override, passed with qsub -A.',
    )
    parser.add_argument(
        '--select',
        default='1',
        help='Optional PBS select resource override. Defaults to 1.',
    )
    parser.add_argument(
        '--walltime',
        default='00:05:00',
        help='Optional PBS walltime override. Defaults to 00:05:00.',
    )
    parser.add_argument(
        '--filesystems',
        help='Optional PBS filesystems resource, for example home:grand.',
    )
    parser.add_argument(
        '--output-file',
        type=Path,
        help='Optional PBS stdout/stderr output file, passed with qsub -o.',
    )
    parser.add_argument(
        '--wait',
        action='store_true',
        help='Wait for successful completion.',
    )
    parser.add_argument(
        '--polling-rate',
        type=float,
        default=10,
        help='Seconds between qstat checks when --wait is used. Defaults to 10.',
    )
    parser.add_argument(
        '--timeout',
        type=float,
        help='Maximum seconds to wait when --wait is used.',
    )
    parser.add_argument(
        '--completion-retries',
        type=int,
        default=5,
        help='Failed completion retries when --wait is used. Defaults to 5.',
    )
    parser.add_argument(
        '--fail-probability',
        type=int,
        default=0,
        help='Integer percent chance that the PBS script exits with --fail-exit-code. Defaults to 0.',
    )
    parser.add_argument(
        '--fail-exit-code',
        type=int,
        default=42,
        help='Exit code used when the PBS script randomly fails. Defaults to 42.',
    )
    return parser.parse_args()


def _main():
    args = _parse_args()
    script = Path(__file__).with_name('sleep_hostname.pbs')

    resources = {}
    if args.filesystems is not None:
        resources['filesystems'] = args.filesystems

    variables = {
        'SLEEP_SECONDS': args.sleep_seconds,
        'FAIL_PROBABILITY': args.fail_probability,
        'FAIL_EXIT_CODE': args.fail_exit_code,
    }

    job = submit_script(
        script,
        queue=args.queue,
        select=args.select,
        walltime=args.walltime,
        output_file=args.output_file,
        variables=variables,
        resources=resources,
        qsub_args=['-A', args.account] if args.account is not None else None,
        ensure_completion=args.wait,
        completion_retries=args.completion_retries,
        wait_kwargs={'polling_rate': args.polling_rate, 'timeout': args.timeout},
    )

    print(f'job.id = {job.id}')
    print(f'job.number = {job.number}')
    print(f'job.job_number = {job.job_number}')


if __name__ == '__main__':
    _main()
