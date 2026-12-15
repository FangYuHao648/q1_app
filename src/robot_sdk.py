#!/usr/bin/env python3
"""
Q1Robot 高层易用封装层 (基于启元 Q1 SDK v1.1.8.0)

把底层冗长的 ROS 2 Topic / Service 细节封装成简洁的 Python 方法，
方便在 main.py 或 skills/ 中直接编写业务逻辑，后续新增能力也只需在此扩展。
"""

from pathlib import Path
import threading
import time
from typing import Callable, Optional

import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu
import yaml

from aimdk_msgs.msg import (
    AsrResult,
    Bms,
    CommonRequest,
    CommonState,
    McActionCommand,
    McActionStatus,
    McPresetMotion,
    RequestHeader,
    TouchState,
    TtsPriorityLevel,
)
from aimdk_msgs.srv import (
    CaptureJpegImage,
    GetMcAction,
    GetMute,
    GetVolume,
    LedStripCommand,
    PlayEmotion,
    PlayTts,
    SetMcAction,
    SetMcPresetMotion,
    SetMute,
    SetVolume,
)


class EmotionId:
    """Q1 常用内置表情编号"""

    CALM = 3001        # 平静
    COOL = 3002        # 耍酷
    HAPPY = 3003       # 开心
    CURIOUS = 3004     # 好奇
    CONFUSED = 3005    # 困惑
    NAUGHTY = 3006     # 调皮
    ADMIRE = 3007      # 崇拜
    COQUETRY = 3008    # 撒娇
    SLEEPY = 3009      # 困倦
    BLINK = 3010       # 眨眼
    CLOSE_EYES = 3011  # 闭眼
    LOOK_AROUND = 3012 # 左右环顾


class LedMode:
    """Q1 常用灯带模式编号"""

    OFF = 0             # 全部熄灭
    GREEN_FLOW = 1      # 绿色流水
    RAINBOW = 2         # 彩虹
    RHYTHM = 3          # 律动
    STAR_BLINK = 4      # 星光闪烁
    WHITE_ON = 17       # 白色常亮
    WHITE_BREATH = 20   # 白色呼吸
    CUSTOM_BREATH = 254 # 自定义 RGB 呼吸
    CUSTOM_BLINK = 255  # 自定义 RGB 闪烁


class PresetMotionId:
    """Q1 常用预设上肢动作编号 (需处于基础开发模式且高层运控开启)"""

    RESET = 0          # 恢复默认姿态
    BECKON = 3001      # 招手
    HANDSHAKE = 3002   # 握手
    FIST_BUMP = 3003   # 碰拳
    WAVE_HAND = 3004   # 挥手
    HAPPY = 3005       # 开心动作
    HEART = 3007       # 双手比心
    CHEER = 3008       # 加油
    STRETCH = 3010     # 伸懒腰
    TALK_A = 3012      # 讲话动作 A
    HUG = 3018         # 拥抱
    REFUSE = 3021      # 拒绝


class Q1Robot(Node):
    """启元 Q1 统一控制与感知封装类"""

    def __init__(self, config_path: Optional[str] = None, node_name: str = "q1_app_node"):
        if not rclpy.ok():
            rclpy.init()
        super().__init__(node_name)

        # 读取配置文件
        default_cfg = Path(__file__).resolve().parent.parent / "config.yaml"
        cfg_file = Path(config_path) if config_path else default_cfg
        self.config = {}
        if cfg_file.exists():
            with cfg_file.open("r", encoding="utf-8") as f:
                self.config = yaml.safe_load(f) or {}
        robot_cfg = self.config.get("robot", {})
        self.robot_ip: str = robot_cfg.get("ip", "10.1.1.100")
        self.camera_id: str = robot_cfg.get("camera_id", "head_monocular_centra")
        self.rtsp_url: str = robot_cfg.get(
            "rtsp_url", f"rtsp://{self.robot_ip}:2554/live_{self.camera_id}"
        )
        self.tts_domain: str = robot_cfg.get("tts_domain", "q1_app")

        # 分离回调组：允许在触摸/语音订阅回调内部安全同步调用 Service，不会死锁
        self._srv_cb_group = ReentrantCallbackGroup()
        self._sub_cb_group = MutuallyExclusiveCallbackGroup()

        # 全局复用 Service Client（避免首次创建立即发送导致丢包）
        self._tts_cli = self.create_client(
            PlayTts, "/aimdk_5Fmsgs/srv/PlayTts", callback_group=self._srv_cb_group
        )
        self._emotion_cli = self.create_client(
            PlayEmotion, "/aimdk_5Fmsgs/srv/PlayEmotion", callback_group=self._srv_cb_group
        )
        self._led_cli = self.create_client(
            LedStripCommand, "/aimdk_5Fmsgs/srv/LedStripCommand", callback_group=self._srv_cb_group
        )
        self._get_vol_cli = self.create_client(
            GetVolume, "/aimdk_5Fmsgs/srv/GetVolume", callback_group=self._srv_cb_group
        )
        self._set_vol_cli = self.create_client(
            SetVolume, "/aimdk_5Fmsgs/srv/SetVolume", callback_group=self._srv_cb_group
        )
        self._get_mute_cli = self.create_client(
            GetMute, "/aimdk_5Fmsgs/srv/GetMute", callback_group=self._srv_cb_group
        )
        self._set_mute_cli = self.create_client(
            SetMute, "/aimdk_5Fmsgs/srv/SetMute", callback_group=self._srv_cb_group
        )
        self._camera_cli = self.create_client(
            CaptureJpegImage, "/aima/hal/camera/CaptureJpegImage", callback_group=self._srv_cb_group
        )
        self._preset_cli = self.create_client(
            SetMcPresetMotion, "/aimdk_5Fmsgs/srv/SetMcPresetMotion", callback_group=self._srv_cb_group
        )
        self._get_action_cli = self.create_client(
            GetMcAction, "/aimdk_5Fmsgs/srv/GetMcAction", callback_group=self._srv_cb_group
        )
        self._set_action_cli = self.create_client(
            SetMcAction, "/aimdk_5Fmsgs/srv/SetMcAction", callback_group=self._srv_cb_group
        )

        # 缓存最新电池状态
        self._latest_bms: Optional[Bms] = None
        self._bms_event = threading.Event()
        self._bms_sub = self.create_subscription(
            Bms,
            "/aima/hal/bms/state",
            self._internal_bms_cb,
            qos_profile_sensor_data,
            callback_group=self._srv_cb_group,
        )
        self._user_subs = []

        # 启动后台多线程执行器，主线程可直接顺序写业务代码
        self._closed = False
        self._executor = MultiThreadedExecutor(num_threads=4)
        self._executor.add_node(self)
        self._spin_thread = threading.Thread(target=self._spin_worker, daemon=True)
        self._spin_thread.start()
        time.sleep(0.2)  # DDS 匹配预热 200ms

    def _spin_worker(self) -> None:
        while rclpy.ok() and not self._closed:
            try:
                self._executor.spin_once(timeout_sec=0.1)
            except Exception:
                if self._closed:
                    break

    def _internal_bms_cb(self, msg: Bms) -> None:
        self._latest_bms = msg
        self._bms_event.set()

    def _build_common_req(self) -> CommonRequest:
        req = CommonRequest()
        req.header.stamp = self.get_clock().now().to_msg()
        return req

    def _call_srv(self, client, request, srv_name: str, timeout_sec: float = 3.0, retries: int = 2):
        if not client.wait_for_service(timeout_sec=timeout_sec):
            self.get_logger().warning(f"服务不可用 (请确认真机在线): {srv_name}")
            return None

        for attempt in range(retries):
            done_evt = threading.Event()
            future = client.call_async(request)
            future.add_done_callback(lambda _: done_evt.set())
            if done_evt.wait(timeout=timeout_sec) and future.done():
                result = future.result()
                if result is not None:
                    return result
            self.get_logger().warning(f"{srv_name} 调用超时，重试 ({attempt + 1}/{retries})...")
            time.sleep(0.2)

        self.get_logger().error(f"{srv_name} 调用失败")
        return None

    # ==================== 1. 语音与音量 ====================

    def say(
        self,
        text: str,
        interrupt: bool = True,
        priority: int = TtsPriorityLevel.INTERACTION_L6,
        wait_speak: bool = False,
    ) -> bool:
        """让机器人说一句话。wait_speak=True 时按字数估算等待播报完成。"""
        req = PlayTts.Request()
        req.header = self._build_common_req()
        req.tts_req.text = text
        req.tts_req.domain = self.tts_domain
        req.tts_req.priority_level.value = priority
        req.tts_req.priority_weight = 0
        req.tts_req.is_interrupted = interrupt

        resp = self._call_srv(self._tts_cli, req, "PlayTts", timeout_sec=4.0)
        if resp is None:
            return False

        ok = bool(resp.tts_resp.is_success)
        if ok:
            self.get_logger().info(f"TTS 已播报: 「{text}」")
            if wait_speak:
                time.sleep(max(0.8, len(text) * 0.22))
        else:
            self.get_logger().error(f"TTS 失败: {resp.tts_resp.error_message}")
        return ok

    def get_volume(self) -> Optional[int]:
        """查询当前音量 (0~100)"""
        req = GetVolume.Request()
        req.request = self._build_common_req()
        resp = self._call_srv(self._get_vol_cli, req, "GetVolume")
        if resp and resp.response.header.code == 0:
            return int(resp.audio_volume)
        return None

    def set_volume(self, volume: int) -> bool:
        """设置音量 (0~100)"""
        volume = max(0, min(100, int(volume)))
        req = SetVolume.Request()
        req.request = self._build_common_req()
        req.audio_volume = volume
        resp = self._call_srv(self._set_vol_cli, req, "SetVolume")
        return bool(
            resp
            and resp.response.header.code == 0
            and resp.response.status.value == CommonState.SUCCESS
        )

    def get_mute(self) -> Optional[bool]:
        """查询是否静音"""
        req = GetMute.Request()
        req.request = self._build_common_req()
        resp = self._call_srv(self._get_mute_cli, req, "GetMute")
        if resp and resp.response.header.code == 0:
            return bool(resp.is_mute)
        return None

    def set_mute(self, mute: bool) -> bool:
        """设置静音开关"""
        req = SetMute.Request()
        req.request = self._build_common_req()
        req.is_mute = bool(mute)
        resp = self._call_srv(self._set_mute_cli, req, "SetMute")
        return bool(
            resp
            and resp.response.header.code == 0
            and resp.response.status.value == CommonState.SUCCESS
        )

    # ==================== 2. 面部表情与灯带 ====================

    def emotion(self, emotion_id: int = EmotionId.HAPPY, loop_count: int = 1) -> bool:
        """播放内置表情 (默认 3003 开心，见 EmotionId 常量)"""
        req = PlayEmotion.Request()
        req.header = self._build_common_req()
        req.type = "emotion"
        req.emotion_ids = [int(emotion_id)]
        req.file_paths = []
        req.priority = 0
        req.loop_count = int(loop_count)

        resp = self._call_srv(self._emotion_cli, req, "PlayEmotion")
        if resp is None:
            return False
        return resp.header.header.code == 0 or resp.header.status.value == CommonState.SUCCESS

    def led_strip(
        self,
        mode: int = LedMode.RAINBOW,
        r: int = 0,
        g: int = 200,
        b: int = 255,
        period_ms: int = 1500,
    ) -> bool:
        """控制灯带效果 (见 LedMode 常量；254/255 模式支持自定义 RGB 与周期)"""
        req = LedStripCommand.Request()
        req.request = self._build_common_req()
        req.led_strip_mode = int(mode)
        req.r = int(r)
        req.g = int(g)
        req.b = int(b)
        req.period = int(period_ms)

        resp = self._call_srv(self._led_cli, req, "LedStripCommand")
        if resp is None:
            return False
        return resp.header.header.code == 0 and resp.header.status.value == CommonState.SUCCESS

    # ==================== 3. 相机抓拍 ====================

    def capture_jpeg(
        self,
        output_file: str = "captures/snapshot.jpg",
        timeout_ms: int = 5000,
    ) -> Optional[Path]:
        """从头部单目相机抓拍一张 JPEG 图片并保存到本地"""
        out_path = Path(output_file)
        if not out_path.is_absolute():
            out_path = Path(__file__).resolve().parent.parent / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)

        req = CaptureJpegImage.Request()
        req.request = self._build_common_req()
        req.camera_id = self.camera_id
        req.timeout_ms = int(timeout_ms)

        call_timeout = max(6.0, (timeout_ms + 1000) / 1000.0)
        resp = self._call_srv(self._camera_cli, req, "CaptureJpegImage", timeout_sec=call_timeout)
        if resp is None:
            return None

        code = resp.response.header.code
        status = resp.response.status.value
        if code != 0 and status != CommonState.SUCCESS:
            self.get_logger().error(f"抓拍失败: code={code} status={status}")
            return None

        jpeg_bytes = bytes(resp.jpeg.image.data)
        if not jpeg_bytes:
            self.get_logger().error("抓拍返回空图像数据")
            return None

        out_path.write_bytes(jpeg_bytes)
        self.get_logger().info(
            f"图片已保存: {out_path} ({resp.jpeg.width}x{resp.jpeg.height}, {len(jpeg_bytes)} bytes)"
        )
        return out_path

    # ==================== 4. 运控模式 (需基础开发模式) ====================

    def get_mc_action(self) -> Optional[tuple]:
        """读取当前运控模式，返回 (action_desc, status)。读不到时返回 None。"""
        req = GetMcAction.Request()
        req.request = self._build_common_req()
        resp = self._call_srv(self._get_action_cli, req, "GetMcAction", timeout_sec=3.0)
        if resp is None:
            return None
        desc = resp.info.action_desc
        if resp.header.code != 0 or not desc:
            self.get_logger().error(
                "GetMcAction 返回无效: "
                f"code={resp.header.code} desc={desc!r} "
                f"value={resp.info.current_action.value}"
            )
            return None
        return desc, int(resp.info.status.value)

    def _set_mc_action(self, action_desc: str) -> bool:
        """按动作名切换运控模式。action.value 留 0，让机器人按 action_desc 匹配。"""
        time.sleep(0.5)
        req = SetMcAction.Request()
        req.header = RequestHeader()
        req.header.stamp = self.get_clock().now().to_msg()
        req.source = "q1_app"
        req.command = McActionCommand()
        req.command.action_desc = action_desc
        resp = self._call_srv(self._set_action_cli, req, "SetMcAction", timeout_sec=4.0)
        if resp is None:
            return False
        code = resp.response.header.code
        state = resp.response.state.value
        reason = resp.response.state.reason
        if code == 0 and state == CommonState.SUCCESS:
            self.get_logger().info(f"运控已接受切换: {action_desc}")
            return True
        self.get_logger().error(
            f"运控拒绝切换到 {action_desc}: code={code} state={state} reason={reason}"
        )
        return False

    def _wait_mc_running(self, action_desc: str, deadline: float) -> bool:
        """等到指定模式进入 RUNNING。切换过程中的 TRANSITION 不算完成。"""
        while time.monotonic() < deadline:
            current = self.get_mc_action()
            if current is not None:
                desc, status = current
                self.get_logger().info(f"运控状态: {desc} status={status}")
                if desc == action_desc and status == McActionStatus.RUNNING:
                    return True
            time.sleep(0.5)
        return False

    def stand_up(self, timeout_sec: float = 60.0) -> bool:
        """
        从折叠收储站起来。

        官方路径是 STORE_DEFAULT -> BIPED_GROUND_POSE -> STAND_UP，
        STAND_UP 完成后机器人自己进入 BIPED_WALK_RUN，这里不再补发走跑指令。
        只接受折叠、地面准备姿态，或已经在起立过程中。其他姿态直接拒绝。
        """
        current = self.get_mc_action()
        if current is None:
            self.get_logger().error(
                "读不到运动模式。请确认手机 App 是基础开发模式，并且高层运控在线。"
            )
            return False

        desc, status = current
        self.get_logger().info(f"起立前运动模式: {desc} status={status}")
        deadline = time.monotonic() + timeout_sec
        already_up = {
            "BIPED_WALK_RUN",
            "BIPED_WALK_RUN_DEFAULT",
            "BIPED_WHOLE_BODY_CTRL",
            "BIPED_RUN",
        }
        if desc in already_up:
            if status == McActionStatus.RUNNING:
                self.get_logger().info("机器人已经站着，不再发送起立指令。")
                return True
            return self._wait_mc_running(desc, deadline)

        if status == McActionStatus.TRANSITION and not self._wait_mc_running(desc, deadline):
            self.get_logger().error(f"当前模式 {desc} 一直停在切换中，已停止。")
            return False

        if desc == "STORE_DEFAULT":
            steps = (
                ("BIPED_GROUND_POSE", "BIPED_GROUND_POSE"),
                ("STAND_UP", "BIPED_WALK_RUN"),
            )
        elif desc == "BIPED_GROUND_POSE":
            steps = (("STAND_UP", "BIPED_WALK_RUN"),)
        elif desc == "PASSIVE_DEFAULT":
            # 零力矩急停可直接进入站起，站起结束后机器人自己切到走跑模式。
            steps = (("STAND_UP", "BIPED_WALK_RUN"),)
        elif desc == "STAND_UP":
            steps = ((None, "BIPED_WALK_RUN"),)
        else:
            self.get_logger().error(
                f"当前是 {desc}。这条指令只从折叠收储 STORE_DEFAULT 起立，不会强行切换其他姿态。"
            )
            return False

        for command, expected in steps:
            if command is not None and not self._set_mc_action(command):
                return False
            if not self._wait_mc_running(expected, deadline):
                self.get_logger().error(f"等待 {expected} 稳定超时，已停止后续指令。")
                return False

        self.get_logger().info("起立完成，当前是走跑模式。先不要推机器人。")
        return True

    # ==================== 5. 预设上肢动作 (需基础开发模式) ====================

    def preset_motion(self, motion_id: int = PresetMotionId.WAVE_HAND) -> bool:
        """
        执行预设上肢动作 (如 3004 挥手)。
        注意：需处于「基础开发模式」且机器人稳妥站立、周围 2 米清空！
        """
        from common.mc_action_switcher import McActionSwitchOptions, McActionSwitcher

        switcher = McActionSwitcher(self)
        res = switcher.switch_to(
            "BIPED_WHOLE_BODY_CTRL",
            McActionSwitchOptions(source="sdk_rpc", total_timeout=20.0),
        )
        if not res.success:
            self.get_logger().error(f"无法切入全身控制模式: {res.message}")
            return False

        req = SetMcPresetMotion.Request()
        req.header = RequestHeader()
        req.header.stamp = self.get_clock().now().to_msg()
        req.source = "sdk_rpc"
        req.motion = McPresetMotion()
        req.motion.value = int(motion_id)
        req.interrupt = True

        resp = self._call_srv(self._preset_cli, req, "SetMcPresetMotion")
        return bool(resp and resp.response.header.code == 0)

    # ==================== 6. 传感器事件订阅 ====================

    def get_latest_bms(self, wait_sec: float = 2.0) -> Optional[Bms]:
        """获取最新一帧电池状态（电量百分比为 msg.remaining_capacity_percentage）"""
        if self._latest_bms is None and wait_sec > 0:
            self._bms_event.wait(timeout=wait_sec)
        return self._latest_bms

    def on_touch(self, callback: Callable[[TouchState], None]) -> None:
        """注册触摸事件回调 (msg.sensor_id=1 头部, msg.event_type: 1单击/2双击/8左滑/9右滑)"""
        sub = self.create_subscription(
            TouchState,
            "/aima/hal/touch/state",
            callback,
            qos_profile_sensor_data,
            callback_group=self._sub_cb_group,
        )
        self._user_subs.append(sub)

    def on_asr(
        self, callback: Callable[[AsrResult], None], final_only: bool = True
    ) -> None:
        """注册语音识别结果回调 (默认仅触发 is_final=True 的完整识别文本)"""

        def _wrapped(msg: AsrResult) -> None:
            if final_only and not msg.is_final:
                return
            if msg.text.strip():
                callback(msg)

        sub = self.create_subscription(
            AsrResult,
            "/aima/agent/asr_result",
            _wrapped,
            qos_profile_sensor_data,
            callback_group=self._sub_cb_group,
        )
        self._user_subs.append(sub)

    def on_imu(self, callback: Callable[[Imu], None]) -> None:
        """注册机身 IMU 惯导回调 (/aima/hal/imu/state，用于抱起/晃动检测)"""
        sub = self.create_subscription(
            Imu,
            "/aima/hal/imu/state",
            callback,
            qos_profile_sensor_data,
            callback_group=self._srv_cb_group,
        )
        self._user_subs.append(sub)

    # ==================== 7. 生命周期控制 ====================

    def spin_forever(self) -> None:
        """保持主线程运行，持续监听触摸/语音回调，按 Ctrl+C 优雅退出"""
        self.get_logger().info("进入持续监听模式 (按 Ctrl+C 退出)...")
        try:
            while rclpy.ok() and not self._closed:
                time.sleep(0.2)
        except KeyboardInterrupt:
            self.get_logger().info("收到退出信号，正在关闭...")

    def close(self) -> None:
        """释放节点与 ROS 2 资源"""
        if self._closed:
            return
        self._closed = True
        self._spin_thread.join(timeout=1.0)
        try:
            self._executor.remove_node(self)
            self._executor.shutdown()
        except Exception:
            pass
        self.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
