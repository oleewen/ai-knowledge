"""Measure a warm schedule on a checkout with verified isolation and stable load."""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from .measurement import compare
from .regression import Gate, SUITES, schedule, validate_schedule_load
from .receipt import read_evidence


class Trial(Gate):
    """Use the normal round lock and validation, with a private receipt per trial."""

    def __init__(self, repo, allocation):
        super().__init__(repo)
        self.allocation = allocation
        self.private = self.root / ("trial-" + uuid.uuid4().hex)

    def _allocation(self, state):
        return self.allocation

    def _ensure_locked(self, *args):
        root = self.root
        try:
            self.root = self.private
            return super()._ensure_locked(*args)
        finally:
            self.root = root

    def coverage(self, identity):
        result = {}
        for suite in SUITES:
            report = json.loads(read_evidence(self.private / identity / suite / "report.json"))
            for row in report["results"]:
                details = row["details"]
                result[suite, row["identity"]] = (
                    row["status"], details["cases"], sorted(details.get("collected", [])),
                    sorted(details.get("skipped", [])))
        return result

    def measure(self, baseline=None):
        folder = self.root / "measurements"
        before = set(folder.glob("*.json"))
        state = self.ensure(baseline)
        identity = state["round_id"]
        runs = [data for path in set(folder.glob("*.json")) - before
                if (data := json.loads(read_evidence(path)))["round_id"] == identity]
        round_run, = [run for run in runs if run["phase"] == "round"]
        if round_run["conditions"]["outcome"] != "PASS" or round_run["elapsed"] <= 0:
            raise ValueError("无有效轮次计时")
        return state, self.coverage(identity), round_run, runs


def sample(repo, load):
    total = int(os.getenv("AGENT_RELEASE_JOBS") or os.getenv("TEST_JOBS") or os.cpu_count() or 1)
    if not 2 <= total <= (os.cpu_count() or 1) or os.getenv("TEST_FAIL_FAST") == "1":
        raise ValueError("并发预算不足或启用了快速失败")
    serial = ({}, "")
    warmup = Trial(repo, serial)
    state, coverage, run, runs = warmup.measure()
    serial_jobs = dict.fromkeys(SUITES, total)
    if run["conditions"]["jobs"] != serial_jobs:
        raise ValueError("预热预算不匹配")
    seconds = {name: end - start for kind, name, start, end in run["events"] if kind == "execute"}
    integration, = [r for r in runs if r["phase"] == "suite" and r["conditions"]["sample"] == ["integration"]]
    files = {f["name"]: f["end"] - f["start"] for f in integration.get("files", [])}
    rows = []
    profile = dict(seconds=seconds, files=files, samples=rows, warmup=state["round_id"])
    parallel = schedule(profile, total)
    if not parallel[0]:
        raise ValueError("预热计时无效")
    conditions = dict(machine=platform.platform(), tools=sys.version, jobs=total, load=load,
                      sample=state["inputs"]["plan"], baseline=state["baseline"],
                      isolated=True, coverage="same", nested=1, outcome="PASS")
    for mode in ["off", "on"] * 3:
        trial = Trial(repo, parallel if mode == "on" else serial)
        result, observed, run, _ = trial.measure(state["baseline"])
        if observed != coverage or result["inputs"]["plan"] != conditions["sample"]:
            raise ValueError("计划、覆盖或跳过项变化")
        jobs = run["conditions"]["jobs"]
        if jobs != (parallel[0] if mode == "on" else serial_jobs):
            raise ValueError("实测额度与计划不符")
        rows.append(dict(phase="round", temperature="warm", mode=mode, conditions=conditions,
                         seconds=run["elapsed"], round_id=result["round_id"],
                         jobs=jobs, measured_load=run["conditions"].get("load")))
    validate_schedule_load(rows)
    comparison = compare(rows)
    if not comparison:
        raise ValueError("样本不可比")
    tmp = warmup.root / uuid.uuid4().hex
    with tmp.open("x") as stream:
        json.dump(profile, stream, allow_nan=False)
    tmp.replace(warmup.root / "schedule.json")
    return comparison


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true", required=True,
                        help="确认两套件的可写路径和夹具已隔离")
    parser.add_argument("--load", required=True, help="负载组标签。六轮实测的一分钟平均负载须为非负有限值，极差不得超过 1")
    args = parser.parse_args()
    print(json.dumps(sample(Path.cwd(), args.load.strip())))
