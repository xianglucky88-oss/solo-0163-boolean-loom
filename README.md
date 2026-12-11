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

[产品规格](PROJECT_SPEC.md)列出边界、模块职责和公开工作流。示例会核对可观察结果。正式测试套件留待后续工作。

## 异序规则包交接

`dump_package` 把选定的具名规则写成逐行 UTF-8 发布包；多条规则共用的可达节点只写一份记录。接收端变量顺序可以与源库不同：

```python
from booleanloom import Manager, Order, dump_package, import_package, import_stream

package = dump_package(manager, {"门限": root})
receiving = Manager(Order(("c", "a", "b")))     # 变量相同、顺序不同
roots = import_package(receiving, package)      # {'门限': <本地根>}
assert all(accepts(receiving, roots["门限"], a) == accepts(manager, root, a)
           for a in assignments)
```

`import_package` 也接受完整字节串、文件对象或字节块序列；不可重读的链路可以用 `PackageReceiver`/`import_stream` 逐块送入，切分可以落在多字节字符或转义中间。看到结束记录并整包校验通过前，新规则不可见。写出端输出共享节点，读取端同时接受旧版逐规则重复结构的包。

失败按 `PackageEncodingError`（非法 UTF-8）、`PackageRecordError`（错误记录或引用）、`PackageIncompleteError`（结束记录缺失）、`PackageTrailingError`（结束后多余记录）和 `RebuildLimitError`（重建超额）区分；接收端在失败后保留原查询结果与可用额度，随后可继续接入合法包。额度按已有节点之外实际新增的节点数计算：恰够时交付，不足时完整拒绝。

`python3 -B -m booleanloom package` 演示异序导入与逐字节流式交付。`python3 -I tests/verify_rule_handoff.py` 运行完整交接验证。
