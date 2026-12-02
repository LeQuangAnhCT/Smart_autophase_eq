"""Explicit transport transitions; no driver or Qt dependency."""
from enum import StrEnum


class MeasurementState(StrEnum):
    IDLE = 'idle'
    STARTING = 'starting'
    RUNNING = 'running'
    HOLD = 'hold'
    CAPTURING = 'capturing'
    STOPPING = 'stopping'
    FAULT = 'fault'


class Transport:
    transitions = {
        MeasurementState.IDLE: {'starting', 'capturing'},
        MeasurementState.STARTING: {'running', 'idle', 'fault'},
        MeasurementState.RUNNING: {'hold', 'capturing', 'stopping', 'fault'},
        MeasurementState.HOLD: {'running', 'stopping', 'fault'},
        MeasurementState.CAPTURING: {'running', 'idle', 'stopping', 'fault'},
        MeasurementState.STOPPING: {'idle', 'fault'},
        MeasurementState.FAULT: set(),
    }

    def __init__(self):
        self.state = MeasurementState.IDLE

    def enter(self, state):
        state = MeasurementState(state)
        if state != self.state and state not in self.transitions[self.state]:
            raise ValueError(f'Invalid transport transition: {self.state} -> {state}')
        self.state = state
