#!/usr/bin/env python3
"""从折叠收储起立。会驱动全身电机，只在平地、四周留空、有人看护时使用。"""

from robot_sdk import Q1Robot


class StandUpSkill:
    """把折叠着的机器人站起来，不改动摸头互动。"""

    def __init__(self, robot: Q1Robot):
        self.robot = robot

    def run(self) -> bool:
        print("即将从折叠姿态起立。请确认机器人在平地上，四周留出空地，人离远一点。")
        self.robot.say("我要站起来了，请离我远一点", wait_speak=True)
        return self.robot.stand_up()
