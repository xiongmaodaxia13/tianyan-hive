# 文件来源与整理记录

本候选仓库从项目已经整理供公开使用的 DF 社区离线复现稿取材。所有运行输入、代码、文档与码板均在这份目录内可用。

| 仓库文件 | 来源与处理 |
| --- | --- |
| `tianyan_hive/detect_rx_rings.py`、`tianyan_hive/assets/rx_ring_spec.json` | 复现稿的原有离线检测器及示例规格 |
| `tianyan_hive/dock_geometry.py`、`examples/binding.json` | 复现稿的对接坐标计算与合成参考点 |
| `examples/synthetic_marker.png`、`examples/calibration.json` | 复现稿的程序生成斜视圆环，与对应已知变换配套 |
| `tianyan_hive/make_example.py` | 复现稿的合成数据生成器，调整入口和输出目录 |
| `board/ground_board_A4.pdf`、`board/layout.json`、`board/README.md` | 复现稿的 A4 地面定位码板、设计坐标和拼接说明 |
| `docs/hardware.md`、`docs/geometry.md`、`requirements.txt` | 复现稿的装配与坐标资料，更新仓库相对链接与运行方式。依赖以版本清单引用 |
| `README.md`、`tianyan_hive/__init__.py`、`tianyan_hive/__main__.py`、`tests/test_demo.py`、`.gitignore` | 本次整理新增的统一离线入口、示例回归及仓库说明 |
| `docs/field-results.md` | 12 月 2 日地面和实飞回执的人工摘录，保留测试范围、时间和验收指标 |
| `LICENSE` | 作者为原创离线代码选定的 MIT 许可 |
| `media/tianyan-hive-demo.mp4` | 为公开演示整理的项目视频，可作为发布附件单独分发 |

发布内容范围为自有离线示例、两页 A4 码板、装配和计算说明及现场结果摘要。工作区原始航次、未剪辑现场素材、运行参数、账号与采购记录、预先生成的本地演示输出、硬件控制代码及外部固件和 SDK 仍保存在各自源档案。
