# 天眼蜂巢 · 无人机机场离线复现

天眼蜂巢是一个用二手写字机滑架改装的无人机机场原型。飞机回落后，滑架带着定位相机和无线充电发射端移动。定位相机从下方看码板和机腹圆环，程序用它们计算充电对接目标。

本仓库提供可独立运行的圆环定位、对接目标计算和地面码板。示例使用合成照片、已知平面变换和演示用偏置，运行时读取本地文件并输出结果。 [实机测试摘要](docs/field-results.md) · [硬件结构](docs/hardware.md)

## 运行离线示例

在仓库根目录运行。依赖安装一次，随后可离线运行。以下命令已用 Python 3.14 验证。

```bash
python -m pip install -r requirements.txt
python -m tianyan_hive --out demo_out
```

| 生成文件 | 内容 |
| --- | --- |
| `demo_out/detection.json` | 圆环候选、图像证据与平面坐标。本样例预期圆心接近 `[32, 32]` mm |
| `demo_out/detection_rectified.png` | 矫正图、候选环和测得的圆心标记 |
| `demo_out/docking_target.json` | 有效偏置 `[4, -3]` mm，计算后的相机目标接近 `[28, 35]` mm |

候选证据不足时仍生成检测报告和矫正图，退出码为 1，终端输出的 `camera_target_plane_mm` 为 `null`。每次运行使用新的输出目录，便于比较结果。

```bash
python -m unittest discover -s tests -v
```

## 换用自己的照片

用[地面码板 PDF](board/ground_board_A4.pdf) 和[标签坐标表](board/layout.json)建立照片与码板之间的平面变换。然后传入照片、与其匹配的标定 JSON，以及同一坐标平面的偏置参考点。

```bash
python -m tianyan_hive --image sample.png --calibration calibration.json --binding binding.json --out sample_out
```

字段和步骤见[坐标约定与计算](docs/geometry.md)。实机安装需另外核验相机高度、码板尺寸和控制器两轴的方向与比例。公开示例的目标坐标用于验证图像和标定。

## 文件与演示

- [检测与计算源码](tianyan_hive/)
- [合成输入和样例坐标](examples/)
- [双页 A4 码板与拼接说明](board/README.md)
- [实机验收结果摘要](docs/field-results.md)
- [文件来源与整理记录](docs/provenance.md)
- [项目演示视频](https://github.com/xiongmaodaxia13/tianyan-hive/releases/download/v0.1.0/tianyan-hive-demo.mp4)

## 许可

本仓库的原创离线代码采用 [MIT](LICENSE)。第三方依赖及商标的权利归各自权利人，依赖按自身许可使用。码板和文档随仓库提供，演示视频也可作为发布附件单独下载。
