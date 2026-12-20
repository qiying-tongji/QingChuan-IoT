# 晴川 · 区域环境监测与预测平台

**项目作者** [qiying-tongji](https://github.com/qiying-tongji)　·　Windows x64　·　Python 3.12　·　MQTT 3.1.1

晴川把课程提供的历史温湿度、气压记录按采集时间回放。发布端只发一次，天气页与分析端分别订阅。关闭天气页的温度订阅时，分析端仍能接收温度、保存记录并计算预测误差。

[下载 Windows 便携版](https://github.com/qiying-tongji/QingChuan-IoT/releases/latest) · [部署与四机验收指南](docs/使用与四机验收.txt) · [项目报告](docs/项目报告.md) · [开发与测试](docs/开发与测试.md)

![站点天气，展示历史读数、趋势和生活建议](docs/images/viewC.png)

## 第一次使用

1. 从 Releases 下载 **QingChuan-Windows-x64.zip**，完整解压到可写目录，双击 **QingChuan.exe**。保留同目录的资源、数据和依赖。
2. 点击「启动单机系统」。等 A 端显示三台客户端上线，在 B 端点「重新回放」。按 Alt+Tab 切换四个窗口。
3. 在 C 端的「订阅设置」取消一个指标，在 D 端检查该指标是否仍在更新。F11 切换全屏。
4. 想直接看完整数据时，打开启动器的「本地历史」，选择「课程数据 · 完整回放」。点击「温度预测」，等待四个模型完成计算。

页面显示的是 **2014 年的历史天气**。位置为模拟站点，穿衣提醒根据回放读数生成。预测目标为下一次采样的温度。

## 四台电脑怎样配合

| 角色 | 职责 | 核心展示 |
| --- | --- | --- |
| A 服务端 | aMQTT 消息代理 | 在线客户端、接收与转发速率、日志 |
| B 发布端 | 加载三份原始文件 | 时间对齐、起点、速度、确认数 |
| C 订阅端 | 接收用户选择的指标 | 站点天气、穿衣建议、自定义阈值 |
| D 分析端 | 独立订阅三项指标 | SQLite、日期筛选、关联分析、四模型预测 |

每台机器使用同一个便携包。局域网模式先启动 A，再连接 C、D，最后启动 B。使用专门的演示网络，端口默认 1883。单机模式仅监听 127.0.0.1，端口为 1889。

![多参数趋势](docs/images/viewcompare.png)

![温度预测与逐点误差](docs/images/viewforecast.png)

## 从源码启动

在 Windows PowerShell 中进入仓库根目录。需使用 64 位 Python 3.12。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\main.py
```

只看已存档温度预测时运行 `src\main.py --forecast`。首次打开数据库时从预装数据创建本机副本。

## 目录

| 路径 | 内容 |
| --- | --- |
| [src](src) | 启动器、四端逻辑、通信、数据库、分析、预测及图标 |
| [assets](assets) | 夜航版界面与站点背景资源 |
| [data](data) | 课程提供的三份原始 TXT 文件 |
| data-seed.sqlite3 | 从完整 MQTT 回放中核对过的 8,203 组历史记录 |
| [docs](docs) | 项目说明、部署与验收、算法和运行截图 |
| [scripts](scripts) | Windows 打包、校验和成品测试 |
| [tests](tests) | 数据一致性、聚合与预测回归测试 |

本仓库为私有课程项目。课程数据和第三方依赖保留各自的来源及权利，便携包内附 ThirdPartyNotices.txt。
