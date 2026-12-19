"""Workarounds for bugs in the pinned pyhon-revived release (0.22.0).

Re-check each one when bumping pyhon-revived.
"""

# The fixes replace private pyhon methods
# pylint: disable=protected-access

from typing import Any

from pyhon.appliance import HonAppliance
from pyhon.commands import HonCommand
from pyhon.helper import str_to_float
from pyhon.parameter.fixed import HonParameterFixed
from pyhon.parameter.range import HonParameterRange
from pyhon.rules import HonRuleSet
from pyhon.typedefs import Parameter


def option_count(parameter: Parameter) -> int:
    """Return how many values a parameter allows, without listing them."""
    if isinstance(parameter, HonParameterRange):
        if parameter.max < parameter.min:
            return 0
        return int((parameter.max - parameter.min) // parameter.step) + 1
    return len(parameter.values)


_pyhon_create_parameters = HonCommand._create_parameters


def _create_parameters(
    self: HonCommand, data: dict[str, Any], name: str, parameter: str
) -> None:
    # hOn can give the oven program low_temp_cooking a default duration of 1
    # minute, below its range. pyhon refused the 1, so the program never started.
    # Such a duration now begins at the shortest one. Other defaults below their
    # range have a meaning, for example "no delay" on dishwashers.
    if (
        name == "prTime"
        and self.appliance.appliance_type == "OV"
        and data.get("typology") == "range"
        and "defaultValue" in data
        and str_to_float(data["defaultValue"])
        < str_to_float(data.get("minimumValue", 0))
    ):
        data = {**data, "defaultValue": data["minimumValue"]}
    _pyhon_create_parameters(self, data, name, parameter)


def _more_options(first: Parameter, second: Parameter) -> Parameter:
    # Same choice as pyhon's HonCommand._more_options, which builds the value
    # list of both parameters only to compare their lengths. Ovens report
    # assistedCookingSession as a range from 0 to 9999999999, so "Show Device
    # Info" filled the memory until the system killed Home Assistant.
    if isinstance(first, HonParameterFixed) and not isinstance(
        second, HonParameterFixed
    ):
        return second
    if option_count(second) > option_count(first):
        return second
    return first


def _parse_conditions(
    self: HonRuleSet,
    param_key: str,
    trigger_key: str,
    trigger_data: Any,
    extra: dict[str, str] | None = None,
) -> None:
    # pyhon's HonRuleSet._parse_conditions with two fixes.
    #
    # 1. Some rules hold a dict without "typology", for example ovens with a
    #    probe send tempSel -> {"probe": {"0": {"maximumValue": "250"}}}. pyhon
    #    treated {"maximumValue": "250"} as another condition and called
    #    .items() on "250", which stopped the whole setup (issue #1). Such
    #    values are skipped, as pyhon-revived does since 0.19.3.
    # 2. pyhon shared one `extra` dict between all values of a trigger, so a
    #    rule could carry the conditions of a sibling value. On ovens with a
    #    probe, "probe connected = 1, so set probe = 1" carried "probe
    #    connected = 0" and never applied. Each nested value now gets its own
    #    copy of the conditions.
    if not isinstance(trigger_data, dict):
        return
    trigger_key = trigger_key.replace("@", "")
    trigger_key = self._command.appliance.options.get(trigger_key, trigger_key)
    for multi_trigger_value, param_data in trigger_data.items():
        for trigger_value in multi_trigger_value.split("|"):
            if isinstance(param_data, dict) and "typology" in param_data:
                self._create_rule(
                    param_key, trigger_key, trigger_value, param_data, extra
                )
            elif isinstance(param_data, dict):
                nested = {**(extra or {}), trigger_key: trigger_value}
                for extra_key, extra_data in param_data.items():
                    self._parse_conditions(param_key, extra_key, extra_data, nested)
            else:
                fixed = {"typology": "fixed", "fixedValue": param_data}
                self._create_rule(param_key, trigger_key, trigger_value, fixed, extra)


_pyhon_sync_command = HonAppliance.sync_command


def _sync_command(self: HonAppliance, *args: Any, **kwargs: Any) -> None:
    # pyhon gives the settings the limits of the program: one value when the
    # program fixes it, as most oven programs do with the temperature. An oven
    # takes changes while it cooks, so its settings keep their own limits. An
    # air conditioner needs the limits of the program (_limit_settings).
    try:
        _pyhon_sync_command(self, *args, **kwargs)
    finally:
        if self.appliance_type == "OV" and (command := self.commands.get("settings")):
            for parameter in command.parameters.values():
                if isinstance(parameter, HonParameterRange):
                    parameter.reset_allowed_values()


def apply() -> None:
    """Install the workarounds."""
    setattr(HonCommand, "_create_parameters", _create_parameters)
    setattr(HonCommand, "_more_options", staticmethod(_more_options))
    setattr(HonRuleSet, "_parse_conditions", _parse_conditions)
    setattr(HonAppliance, "sync_command", _sync_command)
