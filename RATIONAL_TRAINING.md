# 可重算有理批训练

本目录在 `booleanloom` 精确布尔条件查询之上，增加了证据数值交付、标签版本对账、
全批有理加权平方误差、单步梯度下降和训练版本发布台账。全部训练算术使用
`fractions.Fraction`，不使用浮点或随机顺序。

## 数据流

1. **证据站**保留原始布尔证据和冻结规则，只运行条件查询并交付数值包：
   - `observation_id`
   - `quality`：旧先验下证据事件的精确质量，即条件查询分母
   - `joint`：规则与证据交事件的精确质量
   - `prediction`：旧先验下的条件预测 `joint / quality`
   - `prediction_derivative`：预测对指定可训练先验坐标的精确导数
   - `weight` / `registered_weight`：登记的正有理观测权重；未显式给出时取 `quality`
2. **标签站**按观测号交付快照或带修订号的补标、更正、撤标事件。
3. **训练端**始终从同一个旧版先验出发，按观测号合并分片、按修订号解决标签冲突，
   然后计算本轮结果。标签变更后使用新的 `training_version` 重算，不复用上一轮参数。
4. **发布台账**按 `training_version` 只发布一次；同版本不同结果保留首次发布结果，
   缺片报送只返回缺片诊断并保留已有发布。

## 精确公式

设本轮有效训练样本集合为 \(V\)，登记权重为 \(w_i>0\)，标签为 \(y_i\)，旧先验下
预测为 \(p_i\)，预测对可训练先验 \(\theta\) 的导数为 \(p'_i\)：

\[
W=\sum_{i\in V} w_i
\]

\[
L=\frac{\sum_{i\in V} w_i(p_i-y_i)^2}{W}
\]

\[
g=\frac{2\sum_{i\in V} w_i(p_i-y_i)p'_i}{W}
\]

指定步长 \(\eta\) 后：

\[
\theta_{\text{raw}}=\theta_{\text{old}}-\eta g
\]

\[
\theta_{\text{new}}=
\min\left(\frac{99}{100},\max\left(\frac{1}{100},\theta_{\text{raw}}\right)\right)
\]

其余先验变量逐字保持旧值。若 \(V\) 为空，梯度和损失按零处理，并且不执行边界裁剪，
`new_prior` 精确等于旧先验（包括旧值位于 `[1/100, 99/100]` 之外的边界情形）。

零质量证据（`quality == 0`）与无当前标签、已撤标签分别记录。它们都不进入 \(V\)。
质量为正但暂时缺标的观测仍出现在 `predictions` 和 `prediction_rows` 中。

## 标签版本规则

标签事件支持以下字段别名：

- 观测号：`observation_id`、`obs_id`、`id`
- 修订版本：`revision`、`version`、`seq`、`sequence`、`label_revision`
- 操作：`label`、`add`、`set`、`update`、`correct`、`correction`、`annotate`
- 撤标：`withdraw`、`revoke`、`remove`、`delete`、`unlabel`、`cancel`，
  或 `withdrawn=true`、`active=false`

同一观测只采用修订键最大的事件。较低修订号的旧报送不会复活已撤标签；相同修订号
但状态冲突会抛出 `LabelConflictError`。所有输出按观测号排序，因此改变分片方式、
分片顺序或事件报送顺序不会改变结果。

## CLI

生成证据站数值包（原始证据只在该规格文件中，输出包不含原始赋值）：

```sh
python3 -B -m booleanloom evidence-pack \
  --spec examples/rational_batch/evidence_spec.json \
  --output examples/rational_batch/evidence_packet.json
```

运行一个完整任务包：

```sh
python3 -B -m booleanloom train-batch \
  --job examples/rational_batch/job_v1.json \
  --ledger examples/rational_batch/ledger.json \
  --output examples/rational_batch/result_v1.json
```

`--job` 可以是单个 JSON 文件，也可以是包含 `job.json`（或 `package.json`、
`manifest.json`）的目录。目录还可包含自动加载的 `evidence/*.json` 与
`labels/*.json`；清单也可用 `evidence_files`、`label_files` 显式引用分片。

不带 `--ledger` 时执行纯计算并返回 `{"status":"completed","result": ...}`。
带台账时返回发布回执；重复版本返回 `already_published`，同版本冲突返回
`version_conflict` 且台账中的首次结果不变。

根目录也提供兼容入口：

```sh
python3 -B train_batch.py train-batch --job path/to/job.json
python3 -B rational_batch_training.py ...
python3 -B solution.py path/to/job.json path/to/result.json
cat inline-job.json | python3 -B solution.py
```

## Python API

```python
from fractions import Fraction
from booleanloom import compute_job, PublicationLedger, submit_job, build_evidence_packet

result = compute_job({
    "training_version": "tv-1",
    "rule_version": "rule-v1",
    "prior_version": "old-prior-v1",
    "label_version": "labels-v1",
    "prior": {"theta": "1/2", "frozen": "1/3"},
    "trainable_variable": "theta",
    "step_size": "1/10",
    "evidence": [
        {
            "observation_id": "o1",
            "quality": "1",
            "weight": "2",
            "prediction": "1/2",
            "prediction_derivative": "1",
        }
    ],
    "labels": {"o1": "1"},
})

assert result["loss"] == Fraction(1, 4)
assert result["gradient"] == Fraction(-1)
assert result["trainable_prior"] == Fraction(3, 5)

ledger = PublicationLedger("publications.json")
receipt = submit_job(job, ledger)
```

使用冻结 Boolean 规则和原始证据生成数值包：

```python
packet = build_evidence_packet({
    "rule_version": "frozen-rule-v1",
    "prior_version": "old-prior-v1",
    "trainable_variable": "a",
    "order": ["a", "b", "c"],
    "clauses": [[["a", True], ["b", True]], [["a", False], ["c", True]]],
    "prior": {"a": "1/2", "b": "1/3", "c": "1/4"},
    "observations": [
        {"observation_id": "o1", "evidence": {"b": True}},
    ],
})
```

`packet["records"]` 可直接作为训练任务的 `evidence` 或放入 `evidence_shards`。

增量标签报送可使用有状态的 `LabelRegistry`：较旧修订号返回 `stale_ignored`，
不会把已撤标签重新激活；同一修订号冲突会抛出 `LabelConflictError`。

```python
from booleanloom import LabelRegistry

registry = LabelRegistry()
registry.ingest_shard(label_shard)
states = registry.states
```

## 输出关键字段

- `predictions`：所有正质量观测在旧先验下的预测，包括缺标观测
- `prediction_rows`：逐样本预测、质量和登记权重
- `samples`：本轮实际计入更新的有效训练样本，含 `prediction`、`weight`、
  `label`、`residual`、`weighted_squared_error`、`gradient_contribution`
- `weights` / `counted_weights`：本轮计入的权重，按观测号索引
- `total_weight`：所有有效训练样本权重总量，即归一基准
- `loss` / `weighted_mean_squared_error`：全批加权平均平方误差
- `gradient` / `batch_gradient` / `pre_clipping_gradient`：裁剪参数前的精确批梯度
- `unclipped_trainable_prior`：梯度下降后的原始参数
- `trainable_prior` / `new_prior` / `prior`：裁剪到 `[1/100, 99/100]` 后的完整旧先验
- `frozen_prior`：未训练变量的原值
- `zero_quality_count`、`missing_label_count`、`withdrawn_label_count`：分类计数
- `result_digest`：语义结果的确定性 SHA-256 摘要

## 验证

```sh
python3 -B -m compileall -q booleanloom tests
python3 -B -m unittest discover -s tests -v
```

示例版本的手算结果：

- `demo-rational-batch-label-v1`：`loss=13/48`，`gradient=59/84`，
  `a=361/840`
- `demo-rational-batch-label-v2`（补标 `obs-unlabeled-c-like`、更正 `obs-b`、
  撤标 `obs-c`）：`loss=139/336`，`gradient=-13/84`，`a=433/840`

两个版本都从同一个旧先验 `a=1/2` 重算。
