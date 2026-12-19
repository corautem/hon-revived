import logging
from contextlib import suppress

from pyhon.appliance import HonAppliance
from pyhon.parameter.range import HonParameterRange
from pyhon.typedefs import Parameter

from .typedefs import HonEntityDescription, HonOptionEntityDescription, T

_LOGGER = logging.getLogger(__name__)


def unique_entities(
    base_entities: tuple[T, ...],
    new_entities: tuple[T, ...],
) -> tuple[T, ...]:
    result = list(base_entities)
    existing_entities = [entity.key for entity in base_entities]
    entity: HonEntityDescription
    for entity in new_entities:
        if entity.key not in existing_entities:
            result.append(entity)
    return tuple(result)


def get_readable(
    description: HonOptionEntityDescription, value: float | str
) -> float | str:
    if description.option_list is not None:
        with suppress(ValueError):
            return description.option_list.get(int(value), value)
    return value


def oven_runs_program(device: HonAppliance) -> bool:
    """Tell a cooking oven from one that is only out of standby."""
    return device.get("onOffStatus") == 1 and not (
        device.get("prCode") == 0 and device.get("remainingTimeMM") == 0
    )


def _is_grill_level(setting: Parameter | None) -> bool:
    return isinstance(setting, HonParameterRange) and setting.max <= 5


def oven_grills_by_level(device: HonAppliance) -> bool:
    """Tell whether the temperature of the program is a grill level, 1 to 5.

    This is the running program, or the one chosen for the next start.
    """
    if not oven_runs_program(device):
        return _is_grill_level(device.settings.get("startProgram.tempSel"))
    # By prCode, because programName is late after a start from Home Assistant
    return any(
        _is_grill_level(program.parameters.get("tempSel"))
        for program in device.commands["startProgram"].categories.values()
        if (code := program.parameters.get("prCode"))
        and float(code.value) == device.get("prCode")
    )
