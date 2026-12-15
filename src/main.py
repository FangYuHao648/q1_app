#!/usr/bin/env python3
"""
启元 Q1 二次开发项目主入口 (main.py)

常用运行方式（在 q1_app 目录下执行）：
  ./run.sh                # 默认执行环境与真机状态自检（不出声、不动电机）
  ./run.sh --greet        # 演示一次打招呼（开心表情 + 彩虹灯带 + 说话）
  ./run.sh --snap         # 抓拍一张头部相机照片存到 captures/snapshot.jpg
  ./run.sh --interact     # 进入持续互动模式（摸头/语音自动响应，Ctrl+C 退出）
  ./run.sh --stand        # 从折叠收储起立（会动全身，先确认周围留空）
"""

import argparse
from robot_sdk import EmotionId, LedMode, Q1Robot
from skills.stand_up import StandUpSkill
from skills.touch_greeter import TouchGreeterSkill


def run_check(robot: Q1Robot) -> None:
    """只读状态自检：本机离线或连接真机时均可安全运行"""
    print("\n================ Q1_APP 状态自检 ================")
    nodes = sorted(set(robot.get_node_names()))
    remote_nodes = [n for n in nodes if n != robot.get_name()]
    print(f"1. 目标机器人 IP : {robot.robot_ip}")
    print(f"2. RTSP 视频流   : {robot.rtsp_url}")
    print(f"3. 发现远端节点数: {len(remote_nodes)}")
    if remote_nodes:
        preview = ", ".join(remote_nodes[:6])
        more = f" ... (共 {len(remote_nodes)} 个)" if len(remote_nodes) > 6 else ""
        print(f"   在线节点示例  : {preview}{more}")
    else:
        print("   提示          : 当前未检测到真机节点（本地离线开发模式正常）")

    bms = robot.get_latest_bms(wait_sec=1.5)
    if bms is not None:
        print(
            f"4. 真机电池状态  : {int(bms.remaining_capacity_percentage)}% "
            f"({bms.voltage / 1000.0:.2f} V, {bms.temperature:.1f} ℃)"
        )
        vol = robot.get_volume()
        mute = robot.get_mute()
        print(f"5. 音频当前状态  : 音量={vol}, 静音={mute}")
    else:
        print("4. 真机电池状态  : 暂未收到报文（连接真机后自动显示）")
    print("=================================================\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="启元 Q1 二次开发主程序")
    parser.add_argument("--check", action="store_true", help="只读自检环境与真机连接状态")
    parser.add_argument("--greet", action="store_true", help="执行一次声光表情打招呼演示")
    parser.add_argument("--text", type=str, default="你好，我是小学生", help="打招呼播报的台词")
    parser.add_argument("--snap", action="store_true", help="从头部相机抓拍一张照片")
    parser.add_argument("--interact", action="store_true", help="启动摸头与语音持续互动技能")
    parser.add_argument("--stand", action="store_true", help="从折叠收储起立，会驱动全身电机")
    args = parser.parse_args()

    robot = Q1Robot()
    try:
        if args.greet:
            robot.emotion(EmotionId.HAPPY)
            robot.led_strip(LedMode.RAINBOW)
            robot.say(args.text, wait_speak=True)
        elif args.snap:
            robot.capture_jpeg("captures/snapshot.jpg")
        elif args.interact:
            skill = TouchGreeterSkill(robot)
            skill.attach()
            robot.spin_forever()
        elif args.stand:
            return 0 if StandUpSkill(robot).run() else 1
        else:
            run_check(robot)
        return 0
    finally:
        robot.close()


if __name__ == "__main__":
    raise SystemExit(main())
