# Boolean Loom

面向要验证约束标签组合及其概率质量的模型工程师。输入为布尔子句、先验独立变量概率以及证据。库返回共享约化有序决策图上的精确概率、后验边际、可行见证。

## 运行

使用 Python **3.11.2**，仅依赖标准库。在仓库根目录直接运行示例。

```sh
python3 -B -m booleanloom compile
python3 -B -m booleanloom --help
```

准备好基础镜像后可以离线构建和执行。`PYTHON_IMAGE` 可指向本地已有的等版本镜像标签。

```sh
docker build --pull=false --network=none -t boolean-loom:local .
docker run --rm --network none boolean-loom:local
```

## API 示例

```python
from booleanloom import Literal as L, Manager, Order, compile_cnf, condition

manager = Manager(Order(("a", "b")))
root = compile_cnf(manager, ((L("a"), L("b")),))
result = condition(manager, root, {"a": "1/2", "b": "1/3"}, {"a": False})
print(result.joint, result.evidence, result.value)  # 1/6 1/2 1/3
```

## 可重算有理批训练

新增的 `booleanloom.rational_batch` / `booleanloom.training` 提供证据数值交付、
标签版本对账、精确加权 MSE、裁剪前批梯度、单步 GD 和训练版本发布台账。完整合同、
JSON 字段与示例见 [RATIONAL_TRAINING.md](RATIONAL_TRAINING.md)。

```sh
python3 -B -m booleanloom evidence-pack \
  --spec examples/rational_batch/evidence_spec.json \
  --output examples/rational_batch/evidence_packet.json
python3 -B -m booleanloom train-batch \
  --job examples/rational_batch/job_v1.json \
  --ledger examples/rational_batch/ledger.json
python3 -B -m unittest discover -s tests -v
```

[产品规格](PROJECT_SPEC.md)列出边界、模块职责和公开工作流。示例会核对可观察结果。正式测试套件留待后续工作。
