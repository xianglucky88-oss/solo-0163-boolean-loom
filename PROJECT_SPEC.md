# Boolean Loom 产品规格

## 使用范围

- 使用者为要验证约束标签组合及其概率质量的模型工程师。
- 输入为布尔子句、先验独立变量概率以及证据。
- 输出为共享约化有序决策图上的精确概率、后验边际、可行见证。
- 模块间依次处理子句规范化、唯一表、有序 Apply、结构约简、精确权重、证据与见证。

## 规则和边界

- CNF 输入是文字子句的合取。变量次序显式给定。约化有序决策图在固定次序上合并相同签名并跳过两支相同的变量。根是所属管理器内的整数句柄，调用方须在原管理器内消费。
- 先验按变量独立，以 Fraction、整数、十进制字符串或分整数字符串输入。概率精确计算。`condition` 的证据概率为零时返回无定义值。`all_marginals` 的分母同时包含约束和证据。
- `restrict` 把证据作为函数代入，`exists` 对变量求存在投影。`cardinality` 按管理器完整变量空间计数，即使函数跳过若干变量。
- `compare` 给出逻辑反例，`disagreement` 核算反例集合的先验质量。`find` 返回按变量序假优先的最小见证。`statistics` 给出可达节点和已分配节点数。
- 最多 64 个变量、1024 条子句和每子句 256 个原始文字。默认节点上限 10000，允许配置至 100000。单次 Apply 至多访问 250000 对子问题，失败构造会回滚。管理器供单线程调用。

- 已编译的具名规则可以整包导出和导入。接收端采用与包相同的变量顺序，复用管理器内的同形节点，整包失败时回滚节点变更。

## 当前工作流

| 命令参数 | 处理过程 | 可观察结果 | 边界 |
| --- | --- | --- | --- |
| `compile` | 规范子句，构图，枚举八种输入 | 全部结果与原始子句一致 | 节点不够时回滚构造 |
| `weighted` | 绑定有理先验，沿子图计算权重 | 根质量 7/24 | 变量先验越界拒绝 |
| `condition` | 构造证据事件，求交，除以证据概率 | 给定 a 取得 1/4 | 零质量证据返回无定义 |
| `marginals` | 固定 a 为假，核算每变量为真的质量 | b 必为真并保留 c 的先验 | 联合零质量时返回无定义 |
| `evidence` | 固定 a 为假，提取剩余支持域并计数 | 只依赖 b，完整域计数为四 | 未知变量拒绝 |
| `equivalence` | 构造对称差，抽取最小反例 | 可复现的三位赋值见证 | 等价根无反例 |
| `count` | 用节点深度恢复跳过的位，比较常量根 | 谓词与真常量计数为 4 与 8 | 假常量返回零 |
| `witness` | 沿可满足的最低分支，原根重新验算 | 返回按序最小可满足赋值 | 无解返回空 |
| `abstract` | 消去 a，检查变量支持和计数 | 剩余函数 b 或 c，计数为 6 | 将量词当固定值会漏掉可延伸赋值 |
| `profile` | 变更输入子句顺序，比较根与节点并集 | 同一根共用三个节点 | 重复计算会虚增占用 |
| `distance` | 对两个函数取异或，按先验计量 | 分歧质量为 3/8 | 未知根拒绝 |
| `evaluate` | 提取一个见证，沿顺序验证赋值 | 见证获接受 | 缺失变量拒绝 |
| `package` | 导出具名根，整包读取并接入同序管理器 | 返回具名本地根和包内及库内节点数 | 顺序不同时拒绝导入 |

## 模块职责

| 路径 | 职责 |
| --- | --- |
| `booleanloom/__init__.py` | 导出公式编译、逻辑运算及精确推断入口。 |
| `booleanloom/__main__.py` | 从命令行运行精确推断和约束示例。 |
| `booleanloom/abstraction.py` | 消去指定变量并保留所有可延伸的外部赋值。 |
| `booleanloom/apply.py` | 用缓存化有序 Apply 构造可共享的二元组合。 |
| `booleanloom/assignment.py` | 将完整赋值校验并按变量顺序绑定。 |
| `booleanloom/budget.py` | 约束单个决策管理器的非终端节点上限。 |
| `booleanloom/clause.py` | 由规范文字序构造一条析取子句。 |
| `booleanloom/cofactor.py` | 在当前变量处分解一个根的两个余因子。 |
| `booleanloom/compiler.py` | 从输入 CNF 构造不可变的规范决策根。 |
| `booleanloom/count.py` | 计数完整域上的满足赋值并处理跳过的变量。 |
| `booleanloom/demo.py` | 提供可手算的约束、假设和等价性示例。 |
| `booleanloom/distance.py` | 计算两个约束判定不一致的先验质量。 |
| `booleanloom/enumerate_small.py` | 为小公式提供有界真值表参照。 |
| `booleanloom/equivalence.py` | 比较两个决策根并从对称差集输出反例。 |
| `booleanloom/evaluate.py` | 求某份完整赋值在决策根上的布尔结果。 |
| `booleanloom/evidence.py` | 将局部证据编码成事件或代入函数。 |
| `booleanloom/literal.py` | 验证并绑定具有正负方向的具名文字。 |
| `booleanloom/manager.py` | 持有一个变量序对应的节点空间和构建事务。 |
| `booleanloom/marginals.py` | 计算约束和证据成立时每个变量为真的概率。 |
| `booleanloom/negate.py` | 沿原有变量顺序翻转终端结果。 |
| `booleanloom/node.py` | 表示非终端决策节点及两条有序分支。 |
| `booleanloom/normalize.py` | 去掉重复文字、永真子句与重复子句。 |
| `booleanloom/order.py` | 绑定布尔变量名称与固定决策顺序。 |
| `booleanloom/posterior.py` | 在证据事件下计算条件质量并区分零分母。 |
| `booleanloom/prior.py` | 精确表示每个变量的独立 Bernoulli 先验。 |
| `booleanloom/profile.py` | 报告根集合各自及合并后可达决策节点数。 |
| `booleanloom/rule_package.py` | 写出并校验完整的具名规则发布包。 |
| `booleanloom/rule_import.py` | 将已校验的规则包接入同序管理器。 |
| `booleanloom/support.py` | 返回真正参与一个布尔函数判定的变量集。 |
| `booleanloom/truth.py` | 计算二元布尔算子的终端真值。 |
| `booleanloom/unique.py` | 合并相同签名并跳过两个分支相同的变量。 |
| `booleanloom/walk.py` | 以子节点先行顺序枚举可达的非终端节点。 |
| `booleanloom/weights.py` | 汇总一个根在独立先验下的精确质量。 |
| `booleanloom/witness.py` | 按变量顺序构造确定性的最小满足赋值。 |

## 规则包格式

发布包为 UTF-8 JSON Lines，每条记录占一行且以换行结束。首行声明 `booleanloom-rules-v1` 和变量顺序。节点记录 `['node', 编号, 变量层, 假分支, 真分支]` 从编号 2 连续分配，0 和 1 保留为终端。节点记录和名称记录 `['rule', 名称, 根编号]` 可以引用之前声明的节点。包尾为 `['end']`，其后无记录。写出端采用逐规则的可达图，包内可以存在相同结构的节点记录。

## 验证

使用 Python 3.11.2 执行公开示例，输出为 JSON。正式测试套件留待后续工作。
