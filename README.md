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

### 联合查询两版规则

`RuleArchive` 先冻结规则版本、先验版本与证据版，查询方再绑定一对规则版本和
一份先验逐工况复算。服务各自换版或离线不影响已发布查询。

```python
from booleanloom import Literal as L, RuleArchive, joint_query

archive = RuleArchive()
archive.publish_rule('station','2024.1',('a','b','c'),((L('a'),L('b')),(L('a',False),L('c'))))
archive.publish_rule('model','2025.3',('c','a','b'),((L('a'),L('b')),(L('b',False),L('c'))))
archive.publish_prior('p-2024',{'a':'1/2','b':'1/3','c':'1/4'})
archive.publish_evidence_version('ev-a',('a','b'))
archive.shard('case-1','ev-a',1,{'a':True})
archive.shard('case-1','ev-a',2,{'b':True})

result = joint_query(archive,[('case-1','ev-a')],('station','2024.1'),('model','2025.3'),'p-2024')
sample = result.samples[0]
print(sample.probabilities,sample.quality)  # both 1/4, neither 3/4; quality 1/6
```

[产品规格](PROJECT_SPEC.md)列出边界、模块职责和公开工作流。示例会核对可观察结果。正式测试套件留待后续工作。
