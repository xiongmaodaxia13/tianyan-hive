# 圆环检测与目标坐标

## 输入

- `--image` 接受可解码的照片或本仓库的[合成照片](../examples/synthetic_marker.png)。圆环半径和线宽见[示例圆环规格](../tianyan_hive/assets/rx_ring_spec.json)。
- `--calibration` 是包含 `H_raw_to_plane_mm` 的 JSON，矩阵将这张照片的像素坐标变换到码板平面。用该图中分布较开的标签角点拟合，留部分独立角点复核。可参照[样例 JSON](../examples/calibration.json)。
- `--binding` 的参考点采用与照片变换相同的原点、轴向、平面和毫米单位。参见[偏置示例](../examples/binding.json)。

## 计算

程序先矫正透视，再沿边缘梯度产生圆心候选，对多条环边用共同圆心拟合。最后根据黑白对比和有效弧段评估候选。`accepted_provisional` 表示当前图像支持候选。实机终验还需采独立图片复核实际位置。

以已核实对接时的相机图心 `C_A` 为基准。同一次安装保持接收端和码板静止，在另一个能看清圆环的视点求圆心 `R_B`。之后用任何和此基准一致的新观测圆心 `R_new` 计算目标。

```text
有效偏置      b = R_B - C_A
新相机目标    C_target = R_new - b
末位差值      e = C_target - C_observed
```

| 字段 | 对应量 |
| --- | --- |
| `camera_aligned_plane_mm` | `C_A`，对接时相机图心 |
| `receiver_reference_plane_mm` | `R_B`，参考视点的接收端圆心 |
| `camera_observed_plane_mm` | `C_observed`，可选，用于独立检查差值 |

移装相机、改动码板或移动发射端后，需重新核定这份标定。滑架走向与行程另由独立轴测量及现场准入核定。

## 重建合成示例

```bash
python -m tianyan_hive.make_example --out synthetic_out
python -m tianyan_hive --image synthetic_out/synthetic_marker.png --calibration synthetic_out/calibration.json --out rebuilt_out
```

合成图和标定矩阵一起生成，以同一平面里的 `[32, 32]` mm 为已知圆心。默认偏置仍来自 [examples/binding.json](../examples/binding.json)。
