#!/usr/bin/env python3
"""
示例技能 1：桌面摸头电子宠物 (折叠态 100% 安全，零电机/关节调用)

升级特性：
- 单击轮换模式：哪怕每次只按一下，也会依次切换 5 种不同表情、灯效、实时电量播报与相机抓拍，告别复读机！
- 软件连击识别：0.6 秒内连按 2 下自动识别为「双击查电量」，连按 3 下识别为「三击撒娇」，兼容只上报 event_type=1 的触摸固件。
- 左右滑摸头 (event=8,9)：立即触发耍酷拍照。
- 轻晃/抱起机身 (IMU)：陀螺仪检测头晕提醒。
"""

import threading
import time
from typing import Optional
from aimdk_msgs.msg import AsrResult, TouchState
from sensor_msgs.msg import Imu
from robot_sdk import EmotionId, LedMode, Q1Robot


class TouchGreeterSkill:
    """桌面摸头电子宠物技能（纯声光表情相机互动，绝不驱动任何关节）"""

    def __init__(self, robot: Q1Robot, shake_threshold: float = 2.5):
        self.robot = robot
        self.shake_threshold = shake_threshold
        self._last_shake_ts = 0.0
        self._action_lock = threading.Lock()

        # 连击聚合状态与单击轮换计数
        self._tap_lock = threading.Lock()
        self._tap_count = 0
        self._tap_timer: Optional[threading.Timer] = None
        self._single_tap_idx = 0

    def attach(self) -> None:
        """启动时按配置设置音量、播放上线欢迎动画，并挂载全部传感器"""
        target_vol = int(self.robot.config.get("robot", {}).get("default_volume", 30))
        self.robot.set_volume(target_vol)
        self.robot.get_logger().info(f"已将机器人音量设为 {target_vol}")

        # 上线唤醒反馈
        self.robot.emotion(EmotionId.HAPPY)
        self.robot.led_strip(LedMode.RAINBOW)
        self.robot.say("桌面电子宠物上线啦，摸摸我的头试试吧")

        # 注册触摸、IMU 与语音监听
        self.robot.on_touch(self.handle_touch)
        self.robot.on_imu(self.handle_imu)
        self.robot.on_asr(self.handle_asr, final_only=True)
        self.robot.get_logger().info(
            "🐾 已就绪！每次单按都会换新反应，连按2下查电量，连按3下撒娇，轻晃机身也有彩蛋！"
        )

    def _run_async(self, fn) -> None:
        """在独立短线程执行声光反馈，不阻塞传感器回调"""
        def _worker():
            if not self._action_lock.acquire(blocking=False):
                return
            try:
                fn()
            finally:
                self._action_lock.release()

        threading.Thread(target=_worker, daemon=True).start()

    def handle_touch(self, msg: TouchState) -> None:
        event = int(msg.event_type)
        if event == 0:
            return

        # 左右滑动直接立即响应
        if event in (8, 9):
            self.robot.get_logger().info(f"🖐️ 收到滑摸事件: event_type={event}")
            self._run_async(self._do_photo_snap)
            return

        # 点击事件走 0.6s 聚合窗口，支持软件识别双击/三击
        with self._tap_lock:
            if event == 1:
                self._tap_count += 1
            else:
                self._tap_count = max(self._tap_count, event)

            if self._tap_timer is not None:
                self._tap_timer.cancel()
            self._tap_timer = threading.Timer(0.6, self._flush_taps)
            self._tap_timer.daemon = True
            self._tap_timer.start()

    def _flush_taps(self) -> None:
        with self._tap_lock:
            taps = self._tap_count
            self._tap_count = 0
            self._tap_timer = None

        if taps <= 0:
            return

        self.robot.get_logger().info(f"🖐️ 触发摸头互动: 连续点击次数={taps}")

        if taps == 1:
            self._run_async(self._do_single_tap_cycle)
        elif taps == 2:
            self._run_async(self._do_battery_report)
        else:
            self._run_async(self._do_multi_tap_cute)

    def _do_single_tap_cycle(self) -> None:
        """每次单按轮换一种全新反应，不再重复同一句话"""
        mode = self._single_tap_idx % 5
        self._single_tap_idx += 1

        if mode == 0:
            self.robot.emotion(EmotionId.HAPPY)
            self.robot.led_strip(LedMode.RAINBOW)
            self.robot.say("你好呀，很高兴见到你，今天心情怎么样？")
        elif mode == 1:
            self._do_battery_report()
        elif mode == 2:
            self._do_photo_snap()
        elif mode == 3:
            self.robot.emotion(EmotionId.COQUETRY)
            self.robot.led_strip(LedMode.CUSTOM_BREATH, r=255, g=60, b=180, period_ms=1200)
            self.robot.say("摸摸头会长高吗？我现在身高八十厘米哟")
        else:
            self.robot.emotion(EmotionId.LOOK_AROUND)
            self.robot.led_strip(LedMode.GREEN_FLOW)
            self.robot.say("虽然我现在折叠着休息，但眼睛和耳朵都在认真工作呢")

    def _do_battery_report(self) -> None:
        self.robot.emotion(EmotionId.CURIOUS)
        self.robot.led_strip(LedMode.CUSTOM_BREATH, r=0, g=220, b=220, period_ms=1500)
        bms = self.robot.get_latest_bms(wait_sec=0.5)
        if bms is not None:
            soc = int(bms.remaining_capacity_percentage)
            temp = int(round(bms.temperature))
            self.robot.get_logger().info(f"🔋 当前实时电量: {soc}% ({temp}℃)")
            self.robot.say(f"报告，我现在电量百分之{soc}，电池温度{temp}度，精神满满")
        else:
            self.robot.say("我现在电量很充足，随时待命")

    def _do_photo_snap(self) -> None:
        self.robot.emotion(EmotionId.COOL)
        self.robot.led_strip(LedMode.STAR_BLINK)
        self.robot.say("来，看镜头，给你拍张照")
        ts_name = time.strftime("captures/pet_%H%M%S.jpg")
        saved = self.robot.capture_jpeg(ts_name)
        if saved:
            self.robot.emotion(EmotionId.BLINK)
            self.robot.get_logger().info(f"📸 摸头抓拍成功，已保存至: {saved}")

    def _do_multi_tap_cute(self) -> None:
        self.robot.emotion(EmotionId.ADMIRE)
        self.robot.led_strip(LedMode.CUSTOM_BLINK, r=255, g=50, b=180, period_ms=500)
        self.robot.say("哇，连着摸我这么多下，好开心呀")

    def handle_imu(self, msg: Imu) -> None:
        av = msg.angular_velocity
        spin_mag = abs(av.x) + abs(av.y) + abs(av.z)
        if spin_mag < self.shake_threshold:
            return

        now = time.monotonic()
        if now - self._last_shake_ts < 4.0:
            return
        self._last_shake_ts = now

        self.robot.get_logger().info(f"🌀 检测到机身晃动/抱起 (角速度之和={spin_mag:.2f} rad/s)")

        def _shake_react():
            self.robot.emotion(EmotionId.CONFUSED)
            self.robot.led_strip(LedMode.CUSTOM_BLINK, r=255, g=60, b=0, period_ms=400)
            self.robot.say("哎呀别晃我，有点头晕啦")

        self._run_async(_shake_react)

    def handle_asr(self, msg: AsrResult) -> None:
        text = msg.text.strip()
        self.robot.get_logger().info(f"🎤 听到语音 [{msg.language} conf={msg.confidence:.2f}]: {text}")

        def _asr_react():
            if "你好" in text:
                self.robot.emotion(EmotionId.HAPPY)
                self.robot.led_strip(LedMode.RAINBOW)
                self.robot.say("你好呀，我在呢")
            elif "电量" in text:
                self._do_battery_report()
            elif "睡觉" in text or "晚安" in text:
                self.robot.emotion(EmotionId.SLEEPY)
                self.robot.led_strip(LedMode.WHITE_BREATH)
                self.robot.say("好嘞，那我眯一会儿啦")
            elif "拍照" in text:
                self._do_photo_snap()

        self._run_async(_asr_react)
