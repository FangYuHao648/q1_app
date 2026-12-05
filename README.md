# 启元 Q1 二次开发工程 (`q1_app`)

本项目是与官方底座 `/home/yuhaofang/q1_ws/q1-sdk` 解耦的独立 Python 二次开发工程。
官方 SDK 保持干净只读，您自己的所有业务逻辑、新技能和第三方 Python 库都在本目录迭代维护。

---

## 1. 目录结构

```text
q1_app/
├── config.yaml             # 机器人 IP (10.1.1.100)、相机、默认参数配置
├── run.sh                  # 一键启动包装脚本（自动加载 ROS2 + q1-sdk + .venv）
├── .venv/                  # 独立虚拟环境（已启用 --system-site-packages 兼容 rclpy）
├── captures/               # 相机抓拍图片自动保存目录
└── src/
    ├── main.py             # 主程序入口（命令行开关调度不同功能）
    ├── robot_sdk.py        # 核心封装层 Q1Robot（把复杂 ROS2 消息封装成简单函数）
    └── skills/             # 模块化技能目录（以后每加一个新玩法就新建一个 .py 文件）
        └── touch_greeter.py # 示例技能：摸头/双击报电量/语音互动
```

---

## 2. 快速运行命令

在 `/home/yuhaofang/q1_ws/q1_app` 目录下直接运行 `./run.sh`（无需手动每次敲 `source`）：

```bash
cd /home/yuhaofang/q1_ws/q1_app

# 1) 状态自检（不出声、不动电机，离线或连真机都能测）
./run.sh --check

# 2) 打招呼演示（开心表情 + 彩虹灯带 + 说话）
./run.sh --greet
./run.sh --greet --text "你好，我是学生"

# 3) 头部相机抓拍一张图（保存到 captures/snapshot.jpg）
./run.sh --snap

# 4) 开启持续互动模式（单击摸头打招呼、双击摸头播报电量，按 Ctrl+C 退出）
./run.sh --interact
```

---

## 3. 以后怎么往里面加新功能？

1. **安装新的第三方 Python 库**（如 YOLO、OpenCV 工具或大模型 SDK）：
   ```bash
   /home/yuhaofang/q1_ws/q1_app/.venv/bin/python3 -m pip install <库名>
   ```
2. **新增一个技能**：
   - 在 `src/skills/` 下新建文件（例如 `vision_follower.py`），仿照 `touch_greeter.py` 接收 `robot: Q1Robot` 实例；
   - 直接调用 `robot.say()`、`robot.emotion()`、`robot.led_strip()`、`robot.capture_jpeg()`、`robot.preset_motion()` 等方法；
   - 在 `src/main.py` 中加一个命令行参数（如 `--follow`）即可启动！
3. **补充新的底层 ROS 2 接口**：
   - 统一参考 `/home/yuhaofang/q1_ws/q1-sdk/examples/python/` 下的官方示例，在 `src/robot_sdk.py` 的 `Q1Robot` 类中新增一个方法即可全局复用。
