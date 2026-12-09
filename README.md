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

## 迁移已编译规则

`dump_package` 将选定的具名规则写成完整的发布包，接收端用 `load_package` 读取，或用 `import_package` 将它们接入具有相同变量顺序的管理器。导入返回名称到本地根编号的映射，可用于原有求值入口。

```python
from booleanloom import Manager, dump_package, import_package

package = dump_package(manager, {"门限": root})
receiving = Manager(manager.order)
roots = import_package(receiving, package)
```

`python3 -B -m booleanloom package` 演示整包导入，并分别报告包内记录数和接收库的节点数。

[产品规格](PROJECT_SPEC.md)列出边界、模块职责和公开工作流。示例会核对可观察结果。正式测试套件留待后续工作。
