"""Safe summaries for regression receipts."""
import re


def command_inputs(args):
    """Strip only run.sh scheduling options before the argument boundary."""
    result = []
    iterator = iter(args)
    for arg in iterator:
        if arg == "--":
            return [*result, arg, *iterator]
        if arg == "--jobs":
            value = next(iterator, "")
            if not re.fullmatch("[1-9][0-9]*", value):
                raise ValueError("非法 --jobs 值")
        elif not re.fullmatch("--jobs=[1-9][0-9]*", arg):
            result.append(arg)
    return result


def differences(receipt, baseline, inputs):
    previous = receipt.get("inputs")
    if not isinstance(previous, dict) or previous.keys() != inputs.keys():
        return ["unknown"]
    changed = [key for key, value in inputs.items() if previous[key] != value]
    if not changed and receipt.get("baseline") != baseline:
        return ["unknown"]
    return changed
