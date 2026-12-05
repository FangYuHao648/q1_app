# 启元 Q1 (AgiBot / PrimeBot Q1) 二次开发项目交接文档

## 1. 项目定位与目录边界
- **官方只读 SDK 仓库**：`/home/yuhaofang/q1_ws/q1-sdk`
  - 当前版本：**`v1.1.8.0`**（Git commit `bd4899a`，4 个功能包 `aimdk_msgs` / `aimdk_opencv` / `ruckig_for_qyro` / `aimdk_examples_cpp` 均已 `colcon build` 编译至 `install/`）。
  - 权威参考：`/home/yuhaofang/q1_ws/q1-sdk/docs/zh/接口说明.md`、`SDK快速入门与集成指南.md` 以及 `/home/yuhaofang/q1_ws/q1-sdk/examples/python/` 下的 20 个官方 Python 示例。
  - **原则**：保持 `q1-sdk` 干净只读，不要在其中混入业务代码。
- **用户业务主工程**：`/home/yuhaofang/q1_ws/q1_app`（独立 Git 仓库，所有新功能在此迭代）
  - `config.yaml`：机器人 IP、相机 ID、RTSP 流地址、默认参数
  - `run.sh`：一键启动包装脚本（自动 `source /opt/ros/humble/setup.bash`、`q1-sdk/install/setup.bash`、注入 `examples/python` 到 `PYTHONPATH`，并激活 `.venv`）
  - `.venv/`：使用 `--system-site-packages --without-pip` 创建，安装第三方库请统一执行：
    `/home/yuhaofang/q1_ws/q1_app/.venv/bin/python3 -m pip install <包名>`
  - `src/robot_sdk.py`：高层易用封装类 `Q1Robot`（内置后台 4 线程 `MultiThreadedExecutor` + `ReentrantCallbackGroup`，支持主线程顺序调用及在订阅回调内安全同步调用 Service，不会死锁）
  - `src/main.py`：CLI 入口（支持 `--check` / `--greet` / `--snap` / `--interact`）
  - `src/skills/`：模块化业务技能目录（已有示例 `touch_greeter.py`）

---

## 2. 已实测验证的主机与真机硬件事实（重要避坑）
1. **主机系统与网络**：
   - Ubuntu 22.04.5 LTS，Python 3.10.12，ROS 2 Humble（`ROS_DOMAIN_ID=0`，`RMW_IMPLEMENTATION=rmw_fastrtps_cpp`）。
   - 有线网卡 `enp3s0` 静态 IP `10.1.1.99/24` 直连机器人；Wi-Fi `wlp4s0` 负责连外网。
   - `q1-sdk/aimdk_msgs/config/fastdds_profiles.xml` 已开启 `interfaceWhiteList`（绑定 `127.0.0.1` 与 `10.1.1.99`，20 MB 缓冲），内核 `net.core.rmem_max` / `wmem_max` 已持久化为 `25165824`（24 MB），`ufw` 已关闭。**调试时无需关闭 Wi-Fi**。
2. **真机单板架构（无 `10.1.1.101`）**：
   - 机型：启元 Q1 探索版（SN: `Q37620000030122192601010001`）。
   - **实测该机为单板 `soc0` 集成架构，唯一 IP 为 `10.1.1.100`**（不存在 `10.1.1.101` 板卡）。
   - 相机 `/hal_camera`、RTSP 服务 `/rtsp_video_server`、音频 `/audiomanager_ros2_node`、Agent `/aimrt_agent_node`、22 关节反馈 `/aima/hal/joint/state`、电池 `/aima/hal/bms/state` 全部运行在 **`10.1.1.100`**。
   - 连续视频流地址固定为：`rtsp://10.1.1.100:2554/live_head_monocular_centra`；单帧抓拍 `camera_id` 固定为 `head_monocular_centra`。
3. **`v1.1.8.0` 与旧版 `v1.0.0` 文档的差异**：
   - 轨迹规划模块名为 `ruckig_for_qyro`（旧称 `ruckig_for_primebot`），步进方法为 `otg.update(inp, out)`（非 `otg.calculate`）。
   - 关机接口 `ShutdownTask` 已废弃，改用 `MigrateSystemState`；新增外挂供电 `SetExt12vPower`、停止播音 `StopAudioPlay`；`PlayEmotion` 支持 `type` 为 `"emotion"` / `"file"` / `"image"`。
   - 服务名中的下划线转义为 `5F`（如 `/aimdk_5Fmsgs/srv/PlayTts`），消息/服务类型名则用正常下划线（如 `aimdk_msgs/srv/PlayTts`）。
   - **字段命名不一致注意点**（新增接口封装时务必对照 `q1-sdk/examples/python/`）：
     - 请求头：`PlayTts` / `PlayEmotion` 为 `req.header = CommonRequest()`；`LedStripCommand` / `GetVolume` / `SetVolume` / `GetMute` / `SetMute` / `CaptureJpegImage` 为 `req.request = CommonRequest()`；`SetMcPresetMotion` / `SetMcAction` 为 `req.header = RequestHeader()`。
     - 响应头：`PlayTts` / `PlayEmotion` / `LedStripCommand` 在 `resp.header`；`GetVolume` / `SetVolume` / `CaptureJpegImage` / `SetMcPresetMotion` 在 `resp.response`。
4. **开发者模式与运控互斥规则**：
   - 手机 App 选 **「基础开发模式 (Basic)」**：原厂高层运控在线，可使用 `GetMcAction` / `SetMcAction`、`SetMcPresetMotion`（预设手势）、`/aima/mc/locomotion/velocity`（50Hz 走跑）、`/aima/mc/custom/joint/command`（100Hz 上肢+腰部 10 关节）。
   - 手机 App 选 **「高级开发模式 (Advanced) + 低层运控开发」**：系统会**自动关闭本体高层运控**（此时 `GetMcAction` 无服务端属正常），仅开放 500~1000Hz `/aima/hal/joint/command` 全身 22 关节伺服直控（测试低层前必须平放或吊装机器人，退出前发 `stiffness=0, damping=5` 阻尼帧）。
5. **TTS 语音合成说明**：
   - `/aimdk_5Fmsgs/srv/PlayTts` 为异步入队（返回 `is_success=True` 表示排上队）；离线状态下仅缓存文本（`served_from_cache`）可出声，全新文本需机器人本身连接可上网 Wi-Fi，或改由 PC 端生成音频后通过 TCP `6001` 流式播放（参考 `play_audio_from_pc.py`）。

---

## 3. `Q1Robot` (`src/robot_sdk.py`) 已封装方法速查
- `robot.say(text, interrupt=True, priority=6, wait_speak=False) -> bool`
- `robot.get_volume() -> Optional[int]` / `robot.set_volume(volume: int) -> bool`
- `robot.get_mute() -> Optional[bool]` / `robot.set_mute(mute: bool) -> bool`
- `robot.emotion(emotion_id=EmotionId.HAPPY, loop_count=1) -> bool`（`3001`平静, `3002`耍酷, `3003`开心, `3004`好奇, `3005`困惑, `3010`眨眼 等）
- `robot.led_strip(mode=LedMode.RAINBOW, r=0, g=200, b=255, period_ms=1500) -> bool`（`0`灭, `2`彩虹, `4`星光, `254`自定义呼吸, `255`自定义闪烁）
- `robot.capture_jpeg(output_file="captures/snapshot.jpg", timeout_ms=5000) -> Optional[Path]`
- `robot.preset_motion(motion_id=PresetMotionId.WAVE_HAND) -> bool`（需 Basic 模式，内部通过 `McActionSwitcher` 自动切 `BIPED_WHOLE_BODY_CTRL`）
- `robot.get_latest_bms(wait_sec=2.0) -> Optional[Bms]`
- `robot.on_touch(callback)`（订阅 `/aima/hal/touch/state`）
- `robot.on_asr(callback, final_only=True)`（订阅 `/aima/agent/asr_result`）
- `robot.spin_forever()` / `robot.close()`

---

## 4. 开发与运行规范
- 启动与测试统一在 `/home/yuhaofang/q1_ws/q1_app` 下执行 `./run.sh [--check | --greet | --snap | --interact]`。
- 新增业务功能优先在 `src/skills/` 下新增独立技能类，并在 `src/main.py` 注册 CLI 参数；若需封装新的 ROS 2 话题/服务（如走跑速度 `/aima/mc/locomotion/velocity`、RTSP OpenCV 视频流、上肢 10 关节控制等），先查阅 `/home/yuhaofang/q1_ws/q1-sdk/examples/python/` 对应示例核准字段与 QoS，再扩展 `src/robot_sdk.py`。
