# 猫猫语固定条目进度

显示口径为**已验收固定条目数 ÷ 69,000**。分母沿用最初比较时使用的《现代汉语词典》第 7 版约 69,000 个字词条。基线是 AWLP 书写码本中 133 个公共关系与 72 个固定词及语法项，共 205 项。新增条目必须有规范名、可复现的含义和实际可用的入口。不同写法指向同一含义时只计一次。录音、字体、书写控制记号、任意 UTF-8 文本和只导入索引的外部词条均不增加进度。

```sh
python experiments/language_progress.py
python -m unittest discover -s tests -v
```

脚本先核对冻结基线和已有反例，再按实际语言入口生成并验收候选。它用整数判断是否达到 6,900、13,800 等关口，达到未审计的关口时停止计入候选，保留候选证据供复核。审计检查同义重复、说法与公式不一致、未知被误判为否定、上下文或作用域遗漏。主进度只展示固定条目比值。语义检查的输入和结果留在原始 JSON，供复算。

## 首批验收

「前天」「昨天」「今天」「明天」「后天」各对应发话时刻所在当地日历中的一个明确偏移。五项通过跨年和闰日例子，包含非整小时 UTC 偏移。由于含义不同且进入同一可执行入口，五项计入进度。相同 UTC 时刻的不同写法会合并，跨出目标日的候选会排除。只在明确提供的候选范围内询问事件，缺少本地证据时维持未知。

```sh
awlp-time 集合 --reference 2026-12-02T22:30:00+08:00 --day 明天 --candidates candidate-instants.json --out question.json --domains-out domains.json
awlp-script encode question.json question.meow
awlp-script speak question.meow question.wav --domains domains.json
```

`candidate-instants.json` 是带显式 UTC 偏移的时间戳数组，例如 `["2026-12-03T09:00:00+08:00"]`。当前使用明确的固定偏移；候选范围和发话地点约定由会话应用提供。原始结果在 `experiments/results/language-progress-dev63.json`，本次写出的词表在 `runs/language-dev63/generated-calendar.json`。文本与声音沿用现有线路格式。

## 固定名词生成脚本

从仓库根目录运行。脚本可以先从固定版中英文词网筛选候选，也能从逐项审读表生成可以发音和求值的固定名词。候选不计入已验收条目。两种不同写法指向同一个义项时，只保留一个规范名。历史字表和日历词中已占用的义项也会排除。

```sh
python experiments/produce_cat_words.py --screen 6690 --work runs/language-dev65/screen
python experiments/produce_cat_words.py
python experiments/language_progress.py
```

`data/cat-nouns-review-dev64.tsv` 与 `data/cat-nouns-review-dev65.tsv` 按收录顺序记下中文词形、固定词义编号和中文释义。生成器逐项核对原始唯一映射及直接上位词，验证喵文字往返和接收端的四种证据状态。每批从等距位置抽选若干条渲染、解码 WAV。继续扩充时，重复 `--review` 依次给出旧审读表和新增表，并用 `--previous-report` 指向最新已验收记录。流水线核对旧条目的顺序、词形、编号、上位关系和释义，抵达每个 6,900 项的整数关口后再次验证整张表。保留该关口的审计文件，可继续下一批。

dev73 的固定词表首次达到 6,900 项。先生成名词，再重审动作词，最后复算累计进度。进度命令要求两份词表与两份审计均齐备。缺件时会列出缺失文件，并保留最后一份已验收结果。

`--screen` 生成的审读队列并列显示候选词义和直接上位词的原释义，便于发现中文叫法正确、所属类别却有错的情况。

```sh
python experiments/produce_cat_words.py
python experiments/produce_cat_actions.py
python experiments/language_progress.py
```

重审动作词会核对上一份动作审计所绑定的原名词目录与原始审计，检查原名词编号、上位类别和释义完整保留。若从新环境重建，请把 dev64、dev65、三份 dev68 以及 dev69 至 dev71 的各四份名词审读表按原顺序通过 `--review` 提供给生成器，用 `--previous-report experiments/results/language-nouns-dev70.json` 验证前缀，将旧目录写到 `runs/language-dev71`，并用 `--out` 指向本地重建记录。正式累计关口从上一版名词与动作合计数起算。

整关口要复查完整词表的规范名、义项编号、中文释义，以及同词类的英文源释义。发现精确重复时给出诊断并退出。随后在七个固定反例中复验同一对象约束、缺证、冲突和精确计数，并从原速猫叫重新解码一个含冲突的问句。关口记录保存两份词表的哈希及实际推理证据。统计命令核对门槛与记录一一对应。关口之前可以运行 `python experiments/inventory_checkpoint.py --help` 查看预检用法，预检结果只用于提前识别问题。

关口紧随合计值推进。名词生成器默认读取上一轮的合计凭据。手动提供分片时，指定 `--previous-action-report`、`--previous-action-catalog` 和 `--previous-noun-catalog` 可从同一完整关口续建。这样动作词先补齐某个关口后，追加名词越过同一数字时会核对原凭据并继续。

第一次关口另复查了词源相似度筛出的 45 对近义候选。需要区分的例子包括斜桁纵帆与装于前桅前方的三角帆。释义修订保存在 `data/cat-noun-gloss-revisions-dev73.json`，每条写明规范名、原义项 ID、修订前后文字和理由。自定义审读分片时可用 `--gloss-revisions` 指定同一修订文件。重复写法和义项分别核查，历史词表继续以原拼写与稳定编号重新构建。整关口凭据和逐对审读结果见 [dev73 关口原始审计](../experiments/results/volume-quality-dev73.json)。

运行后用本地生成的词表提问。指定类别时也从同一张表解析词义。接收端可用 `--wordnet` 加载本地词网证据；证据缺失时返回未知。

```sh
awlp-noun --catalog runs/language-dev65/cat-nouns.json ask 蓝鲸 --category 鲸鱼 --meow whale.meow --wav whale.wav
awlp-language receive whale.wav answer.wav --knowledge examples/logic/empty-knowledge.json --wordnet runs/open-codebook-dev46/audit/lexicon.sqlite
```

问「小周有一辆自行车吗」时，可以用 `awlp-noun --catalog runs/language-dev65/cat-nouns.json witness 自行车 小周 --entities items.json --domains-out domains.json --wav bicycle.wav`。`items.json` 是双方共同知道的候选实体编号数组。问句要求同一个实体同时满足所有关系和类型关系。结果的范围由实体数组确定。接收方用包含对应 `domains` 和实有证据的知识库回答。

安装包提供 `awlp-noun`。本地生成目录保存中文 WordNet 的原许可和引用、英文 WordNet 的署名及来源信息。重建路径见[共享词表文档](LEXICON.zh-CN.md)，可分别用 `--sources` 和 `--wordnet` 指定原始档案目录和已构建的索引路径。已验收条目、逐项证据和声音摘要保存在 `experiments/results/language-progress-dev65.json`。

## 给多义词固定一个明确叫法

「指针」在固定源中同时指向钟表上的针和测量仪表上的针。分义表分别收录「钟表指针」与「仪表指针」，沿用不同义项编号。两者可以放入相同的句型，例如分别询问修理台上有哪类指针。

`data/cat-nouns-review-polysemy-dev75.tsv` 在规范名、义项和释义之外，记录初始词形 `source_label`、其全部源编号组成的 JSON 数组 `source_alternatives`、以及能区分其它义项的 `contrast`。只有固定索引仍能复现完整映射，且新增名称不撞已有词形或含义时，条目才可入库。若已收录同一个义项的唯一源词形，保留该词形。表中的限定名称是 AWLP 的编辑选择，来源与对照留在审计中。

词义或直接上位关系有问题时，生成器按固定义项编号保留暂缓记录。例如把连续影视片段判为单张相片会导出错误类别。再遇该编号时，需先解决原有词义或上位关系问题。

```sh
awlp-noun --catalog runs/language-dev75/cat-nouns.json lookup 钟表指针
awlp-noun --catalog runs/language-dev75/cat-nouns.json lookup 仪表指针
python examples/language/qualified_exchange_demo.py
```

独立接收端用自己的类型事实评估两条问句。当台上只有其中一种零件的证据时，对该类型的存在回支持，对另一类型保留未知。逐项释义与声音回执分别见 [分义复核](../experiments/results/qualified-source-review-dev75.json) 和 [原速猫叫收发](../experiments/results/qualified-exchange-dev75.json)。

## 动作词与事件句

`data/cat-actions-review-dev66.tsv` 记下经审读的动作词、固定动词义项、实施者与受体角色，以及明确区分同形词的释义。每项使用现有 `happens`、`instance_of`、`agent_of`，以及该词明确指定的 `patient_of`。地点和时刻也可挂在同一次事件上。这样可以表达谁做了什么，并检查反馈说的是不是同一事件。

```sh
python experiments/produce_cat_actions.py
python experiments/language_progress.py
awlp-action --catalog runs/language-dev67/cat-actions.json clause 抵达 抵达事件 栗栗 --place 门厅 --at 2026-12-02T09:30:00+08:00 --meow arrived.meow --wav arrived.wav
```

dev67 纳入已有动作审读表、新一批日常动作及家务、运动、协作三个并行审读批次。脚本合并时拒绝重复规范名与词义编号。生成所需的词网索引和固定名词表分别按[共享词表文档](LEXICON.zh-CN.md)和上面的名词入库命令重建。

动作词流水线先核对名词审核文件和词表哈希，再检查新增动作与旧字表和名词有没有重复拼写。每个动作核对支持、未知、反驳、冲突，以及「角色证据只出现在另一次事件」五种情形。喵文字恢复原包后才进入求值；等距抽样的猫声也必须恢复同一包和同一证据结论。`language_progress.py` 从两份可核对的词表和审计记录复算一个累计比值。第一道规模关口仍是 6,900 项。

追加动作审读表时，按原收录顺序为每份表重复指定 `--review`。用新目录保存版本时，`--previous-report` 指向上一批审计，脚本从报告还原并校验旧词表和关口。沿用原目录时，脚本直接校验该目录的词表及配套报告。该批通过重复检查、语义用例和猫声抽检后写入审计，后续批次从已验收总数继续。

这个例子询问一次已命名并给定时刻的抵达事件。「人在门厅」只有位置证据，答案仍为未知。相关用例验证结构化动作问句。当前批次的固定词义、猫声哈希和推理结果在 [dev67 入库记录](../experiments/results/language-progress-dev67.json)。

## 在共享范围里问「谁做了」

`awlp-action who` 按候选人逐个求证。发送方给出动作、对象及可选的地点和时刻。每个候选人需要有至少一次事件同时满足这些条件。接收方按自己的证据对每个候选人返回成立、反驳、缺证据或冲突。

```sh
python experiments/produce_cat_actions.py
python examples/language/action_who_demo.py
```

示例让独立进程用猫声问「谁归还了门牌」。两个进程预先共享 `action_events` 和 `action_actors` 两个有限域，发送方用 `--domains` 读取它们，接收方的知识文件也要包含同一个域。一次归还钥匙的记录无法给归还门牌提供支持。两端的域范围不同会拒绝求值。原始证据见 [dev67 问答记录](../experiments/results/action-who-dev67.json)。

## 计算符合类型的不同对象

`awlp-noun count` 支持 `--at-least`、`--at-most` 和 `--exactly` 三种计数问法。每次选择其中一种。`--entities` 是双方共享的对象编号范围，`--categories` 可提供已入库的候选子类名。接收端可用词网验证「蓝鲸是鲸鱼的子类」，并用自己的事实验证每头鲸是否在水族馆。计数按不同对象编号。同一头鲸的「蓝鲸」和「鲸鱼」两条证据只支持一个计数单位。问题的结论限定在公布的候选范围内。

```sh
python examples/language/noun_count_demo.py --mode at-least
python examples/language/noun_count_demo.py --mode at-most
python examples/language/noun_count_demo.py --mode exactly
```

演示用独立收发进程和猫叫 WAV 检查成立、反驳、缺证据及冲突。比如确认一头在馆内，另一头的位置仍未知时，「恰好一头」保持未知。域范围和每次接收的证据见 [dev69 恰好计数实测](../experiments/results/noun-count-exactly-dev69.json)。

## 按实际记录核对时间先后

`awlp-time-order ask` 为两件有明确标识的事生成普通 v1 问句。`awlp-time-order rules` 给收端的本地知识加入两条证据规则。前一事件的实际结束早于后一事件的实际开始，支持严格先后。两个时刻相等或相反，反驳严格先后。仅从日程安排、无关事件或缺少一端的实际记录求值时，问句保持未知。不同记录分别支持和反驳时，回执保留两份证据链。

```sh
python examples/language/time_order_demo.py
```

收端的候选时刻文件用带偏移的 ISO 8601 字符串，例如 `["2026-12-03T08:00:00+08:00","2026-12-03T00:05:00Z"]`。本地知识的 `ends_at` 和 `starts_at` 参数以整数 UTC 秒表示。规则限定于指定事件和候选时刻，表述覆盖仍按原冻结语料统计。收发案例见 [dev70 实际时间顺序](../experiments/results/time-order-dev70.json)。

### 按实际记录表达准确的时间差

`awlp-time-order offset` 把两个已约定事件连成一条陈述。它从前一事件的实际结束时刻算起，用整数秒表达后一事件的确切发生时刻。加 `--ask` 则询问同一件事是否有证据支持。双方的 `ends_at` 与 `occurs_at` 值须使用共同的整数秒基准。询证可以直接使用接收方观测到的两个时点。

```sh
awlp-time-order offset 同次加热 本次取得读数 --seconds 180 --out offset-claim.json
awlp-language encode offset-claim.json offset-claim.wav
python examples/language/offset_action_demo.py
```

收到准确相差 180 秒的实际观测时，收端给出正面证据。只有计划、其他事件或相差 179/181 秒的记录时，开放式询证保留未知。该询证验证是否存在支持记录，精确记录本身的冲突可另用原子问句核对。演示先发送陈述，再独立询证，也从动作词表发出「登记入册」，核对施事、受事和事件编号。原始证据见 [时间与动作收发](../experiments/results/offset-action-exchange-dev76.json)。

## 按证据检查条件的反例

`awlp-condition` 读取含 `if`、`then` 和可选 `bind` 的 JSON 文件，生成对「前件有支持且后件有反证」的查询。比如检查已标记可用的物品里，是否有物品被明确记录为尚未出库就绪。查询的两个条件按同一对象绑定，生成的问句使用现有 v1 格式。

`--mode rows` 逐一查询候选对象。`--mode any` 汇总有限范围内是否存在反例。只有在证据足以排除所有候选反例时，总体查询才返回反驳。部分记录缺失时可保留未知，记录互相矛盾时可保留冲突。结果解释为这项规则在所给记录里的符合情况，是否存在因果关系需要另行求证。

```sh
python examples/language/condition_demo.py
```

示例用独立进程验证六行物品的逐项结果，并对总体问句验证四种证据状态。每条回复都从独立进程写出的猫叫解码。原始问句、接收方记录和实际回复在 [dev71 条件核查](../experiments/results/conditions-dev71.json)。

## 询问测量值是否低于阈值

`awlp-compare below` 生成一条询证问句，分别检查低于阈值与等于或高于阈值的观测。下面把 1% 写成 10,000 ppm。双方应先确认所指测量、非负的相对误差幅值，以及能精确表示所用数值的 ppm 刻度。

```sh
awlp-compare below 所指测量 --property 相对测量误差幅值 --unit ppm --bound 10000 --minimum 0 --out error.json --domains-out sides.json
awlp-language encode error.json error.wav --domains sides.json
python examples/language/compound_logic_demo.py
```

接收端在自己的知识文件中使用同一份 `domains`。收到匹配该问句的回执后，应用可调用 `awlp.observation.threshold_state(reply["fields"])` 合并两侧的证据。恰等于阈值属于后一侧，只有该侧获证时答否。两侧都有正证时返回冲突，均缺证时返回未知。当双方已经统一物理量和单位，`awlp-compare greater` 可以表达两件物品实际测量值的大小关系。六条冻结句的收发证据见 [复合逻辑原速猫声实验](../experiments/results/compound-logic-dev77.json)。

## 说「有一辆自行车」

`awlp-noun open-witness` 默认生成一条陈述，加 `--ask` 可以生成同一意思的询证问句。双方沿用固定词表的自行车义项。问题会检查同一对象的拥有关系和类型证据，收端可以用本地记录证明一辆事先未知的自行车。即使所有已列入名册的候选都被排除，答案仍然可以是未知。

```sh
awlp-noun --catalog runs/language-dev74/cat-nouns.json open-witness 自行车 小周 --meow bicycle.meow --wav bicycle.wav
python examples/language/open_witness_demo.py
```

演示用原速猫叫走独立收发流程，分别发送陈述和询证问句。经复验，冻结语料的「小周有一辆自行车」恢复计入同一 240 句语料。原始例句和收端证据见 [dev74 开放存在](../experiments/results/open-witness-dev74.json)。

## 处所存在与第二次逻辑复核

「医院里有一间药房」和「农场里有一间仓库」都要求同一处所既符合共享类别，又处于实际围界内。「一间」允许多个满足条件的处所。临近医院的药房、农场内仅供饲养牲畜的棚，以及类型和位置分属两个处所的记录均不足以给出支持。定义全文和围界由双方在会话前确认。类别标识包含该定义的摘要，收端使用另一版定义时，类型证据保持待确认。

```sh
python examples/language/facility_exchange_demo.py
python experiments/logic_checkpoint.py
```

新关口回查 48/240 个冻结句例。检查包括逐句意义、原语气、规范化后的重复语句与公式、八处空间及类属修正、166 组参考证据和 20 组实际猫声回读。省略语境会影响部分句例的读法。固定语料比例衡量这 240 个场景里的表达覆盖。实际收发和关口明细见 [处所收发](../experiments/results/facility-exchange-dev78.json)与 [复核记录](../experiments/results/logic-checkpoint-dev78.json)。

原索引中有简体中文词形的名词、动词一共 29,641 个源义项。按每义项最多一个固定条目的口径，加上公共词表与日历词，当前来源的理论上限是 29,851 项，实际还要扣除冲突与误译。另从同一固定英文字典抽出 6,900 个暂无中文对齐的候选，供逐义审定中文名称、含义与证据。这批候选在完成审查和收发验证前保持待审。详见 [源词计数](../experiments/results/source-headroom-dev78.json)与 [候选筛查](../experiments/results/unmapped-screen-dev78.json)。

## 为暂无中文对齐的词义命名

采用固定英文 WordNet 义项 ID，逐项审读中文名称、释义和容易混淆的场景。审读表还保存英文原词、原释义、直接上位义编号与原释义。编译时验证英语来源和类别，检查给定中文名称和源义是否已出现在简体对齐表，再与旧目录统一排重。已有多义词仍通过分义表明确各自范围。新命名属于 AWLP 的编辑成果。

```sh
python experiments/produce_cat_words.py
python experiments/produce_cat_actions.py
python experiments/language_progress.py
python examples/language/translated_exchange_demo.py
```

把「公鸡」「海峡」「活字版框」「筏板基础」「铆接」「加载入内存」分别写成喵文字并发出原速猫叫。收端只从 WAV 读取问题，并使用本地证据求值。对象、位置或事件角色发生变化时，回应随证据更新。逐项来源和实际回执见 [入库复核](../experiments/results/lexicon-admission-dev79.json)和 [新译名的实际收发](../experiments/results/translated-exchange-dev79.json)。

## 区分先后与因果

「因为道路结冰，公交改道了」绑定确实结冰的道路和实际改道的公交线路。附近支路结冰或两件事恰好先后发生都不足以支持这句。「门诊停诊了，因为医生临时出差」按公务出差已经实际发生、临时指安排的读法表达，医生和门诊由上下文指认。提前公告读法还需要独立表达安排及其后果。

```sh
python examples/language/causal_exchange_demo.py
```

两条陈述使用现有关系组合出现实事件、参与者和明确的因果记录。设为同一背景，两端可以分别交换陈述、询证和回执。反向因果、不同参与者和相互冲突的记录可通过例子重放。见 [因果实际收发](../experiments/results/causal-exchange-dev79.json)与 [独立审读及反例](../experiments/results/causal-independent-dev79.json)。

## 条件请求

条件请求的 `when` 保留触发条件，`goal` 保留请求的结果。接收端先回执收到，随后可以查询掌握的触发证据和目标证据。样本例使用百分之一摄氏度的整数刻度。400 对应恰好四度，不能支持「超过四度」。如果同一测温记录同时出现 400 和 401，例子保留冲突。样本可继续保管，只将其排除在指定试验用途外。

降霜例用双方确认的当地「明早」时段和同一苗床，并要求所指幼苗的覆盖状态来自指定的同一盖膜事件。公交例把实际乘坐出租车的事件和替代该班末班车的行程步骤绑定在一起。天气预报、别处降霜和单独预订出租车都仍能留在知识库里供澄清。

```sh
python examples/language/conditional_request_demo.py
```

三条请求与 52 条独立询证回执均从原速猫叫解码。各例资料明确记录范围判断、四个证据状态和收到请求的区别。见 [条件请求实测](../experiments/results/conditional-exchange-dev80.json)和 [独立复核](../experiments/results/conditional-final-review-dev80.json)。

## 第二次固定条目关口

dev80 在恰好 13,800 项停下验收。整表对照规范名、固定源义编号和原释，另人工核对 32 对高相似条目。合并时拒绝 14 个重复或待审条目。例如「鸣响警报器」没有与已收「警报器」稳定区分，「石化作用」的候选释义把来源只限定的植物范围扩成了全部生物遗存。暂留 60 个通过预检的额外词，下一轮从该关口继续。回执的冲突例保留本地正反两份证据。见 [词义复核](../experiments/results/lexicon-editorial-checkpoint-dev80.json)和 [关口原始审计](../experiments/results/volume-quality-dev80.json)。

## 关口之后续编

批次清单指定已经验收的前缀、各来源审读表及需暂缓的义项。合并脚本读取整个已录目录与基础词，统一核对规范名、义项、中文释义和原文定义。接纳时沿清单顺序写表，至下一个关口即截断。查重理由和剩余条目保留在审查记录中。正式进度由目录重建、参考求值和录音抽样核验，再与已有的关口证据一起登记。

```sh
python experiments/admit_lexical_batch.py runs/language-dev84/batch.json
python experiments/admit_lexical_batch.py runs/language-dev84/batch.json --accept
python experiments/produce_cat_words.py
python experiments/produce_cat_actions.py
python experiments/language_progress.py
```

dev81 从 13,800 项续编，纳入此前验证过的 60 条尾批动作。新旧词表的顺序和前两次关口记录使用独立索引复算。见 [批次源义审核](../experiments/results/lexicon-admission-dev81.json)和 [独立复算](../experiments/results/lexicon-replay-dev81.json)。

dev82 扩到 15,260 个固定条目。增收 407 个名词义项和 205 个动作义项，因上位分类错误或跟已录词义重叠暂缓 6 项。双索引复算保留两个已验关口和现有固定目录，共核对 75,250 次证据求值及 40 段抽样原速音频。 [新增批次的审读](../experiments/results/lexicon-admission-dev82.json) · [双目录核对](../experiments/results/lexicon-replay-dev82.json)

dev83 增收 660 项，固定条目达到 15,920。此次有 458 个名词义项和 202 个动作义项。九项因已录近义、字形或固定上位义问题暂缓。双索引核对 78,550 次证据求值及 40 段抽样原速音频，保留前两次关口。 [新增批次审读](../experiments/results/lexicon-admission-dev83.json) · [双目录核对](../experiments/results/lexicon-replay-dev83.json)

dev84 增收 700 项，固定条目达到 16,620。包括 459 个名词义项和 241 个动作义项。11 项因重复或分类范围问题暂缓，双索引复算保持两个关口和历史词表顺序。 [新增批次审读](../experiments/results/lexicon-admission-dev84.json) · [双目录核对](../experiments/results/lexicon-replay-dev84.json)

## 当前状态和先做哪一步

前台例把“关门”解释为本次办理时仍适用的实际停止服务状态。前台后来重新开放时，旧关停记录保留作历史。到达所指西门和等待本次说话者分别有同一受话人及实际时间证据。对方还没到时，等待本身可以已经开始。

手续费例使用同一对账快照和货币单位，记录同一排查轮的实际开始顺位。计划顺位可另行记录。同一核对参加多轮时，每轮有独立顺位属性。如果本轮两项都被记为第一，独立反证与正面记录合成冲突。

```sh
python examples/language/scoped_condition_demo.py
```

两个请求和 89 条证据回执均经原速猫叫解码。收端先确认请求，再分别核对触发条件和目标。见 [原速猫叫交换](../experiments/results/scoped-condition-exchange-dev81.json)和 [独立复核](../experiments/results/scoped-condition-independent-dev81.json)。

## 同一次观察和回应

磁盘条件核对所指存储卷的实际当前读数。旧读数不足以确定当前空间。判定是否已经按要求停写，须知道本次采用的零字节读数，并核对其采集时点和停止动作的起点。同一时段后来采集的零字节读数可以与采用的读数并存。

试卷条件核对原提交学生在指定检查快照上是否签字。退还目标使用同一份试卷、同一学生和同一次交回动作的结果，交回要在实际检查之后或同一计时单位内。垃圾袋条件要求水确实从原袋漏出。套袋动作要在该次漏水之后开始，只新增一个外袋，保留原袋作为内层。同一次套叠既有支持又有反证时，报告冲突。

```sh
python examples/language/event_condition_demo.py
```

三个请求及 164 条证据回执从原速猫声回读。冻结样本达到 58/240。 [音频交换原始记录](../experiments/results/event-condition-exchange-dev82.json) · [独立场景](../experiments/results/event-conditional-independent-dev82.json)

## 何时能说「恰好十份」

双方可以用指纹确认看的是同一份成员表。评估整份协议的附件数还需核对接收方独立留存的正式版本及其完整名册。示例把本地发行记录的摘要预先放在接收方。两边即使同意一份缺项表，接收方也回报范围不符。附件按正式的唯一标识计数，邮件文件或未正式纳入的草案附件不会自动进入名册。

```sh
python experiments/annex_inventory.py
python examples/language/annex_scope_demo.py
```

两条命令使用虚构发行档案。第二条用独立收端回读四组原速猫叫，包含完整名册的支持、反驳与短表的拒判。dev82 的五个数量例暂缓计分。 [名册判断](../experiments/results/annex-inventory-dev82.json) · [音频回读](../experiments/results/annex-exchange-dev82.json)

## 从漏项范围追问到一笔新证据

「账单里有五笔退款」采用恰好五笔的读法。接收方先查本地保存的已发行版本，再核对页码、总行数与每条分录的唯一标识和所属版本。应依正式分类判定退款。一笔原交易可能有数条退款分录，金额的正负也不能代替分类。名册完整时，尚未分类的一行可能让精确数量保持未知。

如果双方的短表漏项，猫猫语回复范围不符。发端听完这条回复，可沿同一会话追问是否有另一笔不同的退款。接收方查自己验证过的分录回执。五条独立分录支持至少有五笔。第六条还必须出自同一版账单，并与前五条分别是不同分录。第六条的分类发生冲突时，独立保存争议分录，追问仍回未知。有确定的额外分录时只返回一个足够的见证。

```sh
python experiments/statement_inventory.py
python examples/language/statement_scope_demo.py
python examples/language/annex_scope_demo.py --out runs/language-dev83/annex-exchange --report experiments/results/annex-exchange-dev83.json
```

例子里的账单和协议均使用虚构发行档案。两条数量句在限定的发行范围下通过复算和原速猫声交换，冻结样本达到 60/240。实物盘点仍需要可核验的本地清点范围和时点。 [账单范围记录](../experiments/results/statement-inventory-dev83.json) · [多轮猫声回读](../experiments/results/statement-exchange-dev83.json) · [旧收端复算](../experiments/results/inventory-interop-dev83.json)

## 同一时点清点实物

车厢例数发话时点确实无人占用的乘客座位。订票状态、其他车厢的记录和先前时点的记录不能替代这节车厢的占位人数。两个来源同时确认同一座位有人和无人时，保留两条证据。

篮子里的土豆按可食块茎清点，柜子里的碗按独立餐用实物清点。别名和显示编号都须对照登记身份，套叠或被遮挡的物件仍在应清点范围内。已确认的仿真模型或餐盘可计作反证。一个缺失类别的物件可能让精确数量保持未知。

```sh
python experiments/survey_inventory.py
python examples/language/survey_scope_demo.py
```

这三段演示使用独立收端保存的构造清点记录。清点记录摘要只绑定当前受信档案，实际清点和真实性由应用提供。原速猫声可回读三个数量句及十五次证据问答。冻结样本达到 63/240。 [本地清点试样](../experiments/results/survey-counts-dev84.json) · [真实 WAV 解码](../experiments/results/survey-exchange-dev84.json) · [旧端复算](../experiments/results/survey-interop-dev84.json)

## 本地筛近义，分批审词

脚本在本地固定词表中检索近义候选。每批最多 24 词，每个新词附原义、上位义和最多四个旧词供辨析。批内重复引用同一旧词时，只保留一份释义。编辑者逐项确认或暂缓，现有入库命令继续核对全部历史词表及关口。

```sh
python experiments/lexical_review_packets.py --batch runs/language-dev85/batch.json --out runs/language-dev85/review-packets/dev85.jsonl --report experiments/results/current-review-packets-dev85.json
```

回放 dev84 的 711 个候选，与一次提供完整历史词表的输入比较，本机同一分词器计数由 1,907,251 降至 300,319。已标注的七组器物近义都出现在前四条参考中。可用 `--tokenizer` 指定本机同一分词器复算，模型调用开销另测。 [回放数据](../experiments/results/lexical-review-packets-dev85.json)

## 第三次逻辑关口

「谁」逐人核验同一次事件的施事和结果。「何时」分别核验排期档案与实际事件时间。在同一个问题范围内，回执可同时列出两条有支持的答案，也可以保留对同一候选的正反证据。人员清单或时间候选表不一致时，接收方回报范围不符。旧时刻表中的时间不能与当前排期拼接，记录写入时刻也不能当作事件发生时刻。

```sh
python examples/language/question_exchange_demo.py
python runs/language-dev86/check_questions.py
```

本轮冻结样本达到 72/240。关口复算 448 个证据场景，检查同一文字及规范化结构重复。六个新问句均从原速猫声解出，覆盖 58 个证据回执和六次范围拒答。 [关口逐句复算](../experiments/results/logic-checkpoint-dev86.json) · [猫声解码记录](../experiments/results/question-exchanges-dev86.json)

## 时间证据各有用途

同一个「什么时候」可以问已经发生的时点、当前安排、档案中的到期日或目前的预报。时间必须和所问对象及记录版本相符。实际除霜时间不回答排期，撤销证书的时间不回答档案到期日，两份预报给出不同时间时均可保留。「你什么时候开始养猫的」询问已验证的养猫经历起点。之后开始照料另一只猫的时点仍可单独询问。六个冻结问句按上述所选读法评测。 [猫声问答](../experiments/results/time-question-exchanges-dev87.json)

## dev88 局部审读

从本地索引为每个候选找近义项，保留原义与用法对照。此次 139 个候选的审读材料共 111,592 字节，全表对照材料为 3,538,385 字节。对 9 组已知对照回放，给 1、2、4 个近邻时分别找回 6、8、9 组；同批候选之间的重合另行比较。这批结果衡量输入字节和案例召回，模型 Token 没有采样。[预算回放](../experiments/results/editorial-budget-dev88.json) · [验收记录](../experiments/results/lexicon-admission-dev88.json)

## dev90 双语对齐与动作词

从对齐词表取得名词候选，从固定版英文来源取得未对齐动作候选。逐项保留释义、区别例和来源编号。比较与旧词的近义，也比较同一批内候选。部分旧词对共用一句定义框架，仍有重要差别，例如光分与光时的单位换算。对「由铁路运送」和「经铁路运送」保留已经收录的一条。涉及词义错配的条目暂缓。

本批接纳 190 个名词和 65 个动作，暂缓 24 项。局部审词材料 218,424 字节，全表对照材料 3,592,163 字节。相似度用于定位候选，表中记录审读决定，实际模型 Token 尚无测量。[近义检查记录](../experiments/results/lexical-near-pairs-dev90.json) · [验收清单](../experiments/results/lexicon-admission-dev90.json)

## dev92 日常词、测量和动作

本批审读 314 项，入库 223 个名词、63 个动作，暂缓 28 项。逐项核对用法，保留功率、压力、电感等量值单位之间的差别。「煮到近干」和已有的「熬至收汁」用法重合，暂缓新词。「无菌」与来源所指的「没有病原生物」范围不同，也暂缓。

提供给审读环节的局部材料为 253,187 字节，全表对照为 3,650,624 字节。两者衡量材料大小，模型 Token 没有采样。旧词与本批候选均保留可复算的相似项清单。[近义检查](../experiments/results/lexical-near-pairs-dev92.json) · [词表验收](../experiments/results/lexicon-admission-dev92.json)

## dev95 状态、工具、度量和操作

本批审读 397 个候选，收录 275 个名词和 90 个动作，暂缓 32 条。保留空速和地速的参考系差别、闰秒调整和普通计时的差别。暂缓与既有共鸣、谴责意义重合的若干新写法，以及与已固定词网含义对不上的「透射」和「网孔」。[近义比较](../experiments/results/lexical-near-pairs-dev95.json) · [词表验收](../experiments/results/lexicon-admission-dev95.json)

## 渐进式审词回放

脚本在本机保留完整材料，送审时只带候选释义、原义和少量近义词。需要细看时，用候选 ID 取回原来的全部对照。正式审词入口可用 `python experiments/progressive_lexical_review.py <完整材料.jsonl> --minimum 3 --out <首轮材料.jsonl> --report <报告.json>`。补查时用 `python experiments/progressive_lexical_review.py <完整材料.jsonl> --out <补查材料.jsonl> --expand <候选ID>`。

四批 1,129 个历史候选在同一本地分词器下复算。完整对照为 475,099 输入 Token。保留至少三条近义词对照后为 394,368 Token，节省 17.0%，保留 9/9 组已标注的旧词对照。至少两条时为 313,578 Token，保留 8/9 组。至少一条时为 232,894 Token，保留 6/9 组，可逐条补查。所有候选补查后都能恢复完整证据。模型判断和实际调用用量尚待实测。[原始回放](../experiments/results/progressive-lexical-review-dev96.json)

## dev97 测量、状态和动作

本批筛查 278 条，入库 167 个名词与 65 个动作，词量达到 18,631/69,000。光通量和照度分别描述光的流量与单位面积接收的光量。回放录音重现已录声音，录制则采集新的声音。暂缓的 46 条包括来自同一旧词义的「重排」「按序排布」，以及仍待核对规范词形和范围的「乾电池」。[入库结果](../experiments/results/lexicon-admission-dev97.json) · [历史暂缓核对](../experiments/results/lexical-hold-history-dev97.json)

首轮审读材料保留至少三条近义词对照。同一本地分词器计数由 118,792 降至 98,892。真实模型用量仍待测。[首轮材料度量](../experiments/results/progressive-lexical-review-dev97.json)

## dev99 单位、度量和日用动作

筛查 329 条候选，入库 214 个名词与 71 个动作，词量达到 18,916/69,000。新增词义包括宽高比、数据率、瓦特时、错写地址和送错地址。旧暂缓记录在排队时筛除，本轮另暂缓 44 条，包括含义与现有泊船费重合的「定泊费」，以及与现有动作重合的「在场目击」。货币按固定来源所指的发行单位区分，词表记录的是语义和发行范围。[入库结果](../experiments/results/lexicon-admission-dev99.json)

首轮材料保留原始词义和三条以上近邻。同一本地分词器计数由 134,349 降至 113,238。实际模型调用用量待测。[首轮材料度量](../experiments/results/progressive-lexical-review-dev99.json)

## dev101 常用动作、状态与物品

并行审读后统一比较 732 条候选，纳入 383 个名词与 319 个动作，固定词量达到 19,618/69,000。新词包括清嗓、批量生产、现金流、温室气体和海底生物。暂缓 30 条，包含旧词「信以为真」及同批可由已有动作与对象类型组合表达的「产下幼犬」。[入库记录](../experiments/results/lexicon-admission-dev101.json)

初筛时将候选和已有词表做繁简归一比对，共发现三个同形冲突，均已暂缓。首轮对照材料用同一本地分词器计数，输入由 305,283 降至 253,539。实际模型调用用量待测。[词形筛查](../experiments/results/lexicon-alias-screen-dev101.json) · [首轮材料度量](../experiments/results/progressive-lexical-review-dev101.json)

## dev102 词量 30% 关口

本次合并了 1,370 条审读记录。35 条因重复、词形或来源含义边界暂缓，例如「停留原地」与已有「停在原地」重合，「微微法拉」与皮法是同一量值。核对后的动词先进入有序候选队列，使这一批也有动作扩充。收录 967 个名词及 115 个动作后，到达 20,700 条门槛。253 条合格候选保存在尾批记录中。[入库及待续清单](../experiments/results/lexicon-admission-dev102.json)

首轮对照用同一本地分词器计数，输入由 614,464 降至 508,842。实际模型调用用量待测。[首轮对照度量](../experiments/results/progressive-lexical-review-dev102.json)

### 共享审词材料

先把引用相同近义词的候选排在同一批，每条参考解释在批内只出现一次。模型用批内行号引用候选，原始义项编号保存在本地。脚本逐条回读全部词义字段和引用顺序。跨批近义检查继续由原有流程独立执行。

| 本地回放 | 原输入 Token | 重排后 | 降幅 |
| --- | ---: | ---: | ---: |
| dev102 完整对照 | 614,464 | 430,200 | 30.0% |
| dev102 首轮对照 | 508,842 | 368,021 | 27.7% |
| dev101 完整对照 | 305,283 | 214,715 | 29.7% |

dev102 重排后的完整对照比现有首轮少 78,642 Token，同时保留了首轮省略的 1,343 条引用。对这批数据，优先给模型完整的重排材料，再观察实际判断质量。

```sh
python experiments/repack_lexical_review.py runs/language-dev102/review.jsonl --out runs/language-dev102/repack-full.jsonl --index runs/language-dev102/repack-full-index.json --report experiments/results/lexical-repack-full-dev102.json --tokenizer /path/to/tokenizer.json
```

输出 JSONL 的每行解成一个请求文本，对应同顺序的本地索引。`--tokenizer` 可省略，此时只统计字节。本地对照尚无真实模型判断或计费数据。[完整对照](../experiments/results/lexical-repack-full-dev102.json) · [首轮对照](../experiments/results/lexical-repack-first-pass-dev102.json) · [前批回放](../experiments/results/lexical-repack-dev101-replay-dev102.json)

## dev103 词量续审

承接 30% 关口的 253 条留存候选，按新版词表复查后收录 213 个名词，达到 20,913/69,000。暂缓 40 条，例如已有「银婚纪念」覆盖「银婚纪念日」，「翼展自重比」容易把来源要求的除法次序读反。重排审读材料把本地分词计数从 117,335 降到 90,540，同时保留全部 1,012 条近邻引用。[入库记录](../experiments/results/lexicon-admission-dev103.json) · [本地分词回放](../experiments/results/lexical-repack-dev103.json)

「奈奎斯特率」参与了一条原速猫叫问句。在有限教学例中，接收端区分恰好达到已给定门槛、明确低于门槛、读数不全、读数属于另一台设备及读数冲突。冻结逻辑基准仍计 192/240。[五种接收证据](../experiments/results/sampling-threshold-dev103.json)

## dev104 逻辑 90% 关口

这次新增 24 句，覆盖寻找责任人和实际行动者、表达看法及担忧、查询最早时刻、转述他人说法等。比如「最早什么时候能复诊？」需要先核实所有更早的候选时间。只查到九点有空时，九点是否最早仍是未知。「她说那项检查可以免做」可以核实谁说过什么，实际豁免授权由另一份证据决定。本次时距用虚构数据和双方约定的时钟规则验证。[原速猫声交换](../experiments/results/contextual-exchanges-dev104.json)

第九关重新审计 216/240 条冻结表达，比较规范化公式及原文以剔除重复。新收录的 24 句完成 169 条主求值和 7 条引用原命题的独立复核。旧版 dev77 接收端另从原速录音回读了 10 条选取的试验。[关口审计](../experiments/results/logic-checkpoint-dev104.json) · [旧版接收端](../experiments/results/contextual-legacy-dev104.json)

## dev105 假设与现实各用自己的证据

新增 5 条冻结读法。反事实测试含带伞、不断电、较早相识，可能性测试含外部服务拒绝请求和无雨仍积水。接收端分别执行两个约定模型的规则。只支持一个情景，可以证实「可能」；它同时可能遇到另一个情景提供足够反证，使「每个情景都会」为假。缺证及世界内部矛盾各有独立状态。五组原速交换共 40 条主回复、10 条现实隔离检查和 5 条变更名单拒绝。旧版 dev77 单独求值了 15 条。[原速交换](../experiments/results/scenario-exchanges-dev105.json) · [旧版重放](../experiments/results/scenario-legacy-dev105.json)

## dev106 冻结逻辑 100% 关口

冻结基准的 240 条读法全部纳入复算。最后 19 条覆盖充分条件、让步、跨句指代、先后顺序和数值上限。例如「后者是真的」需要核对两份材料的顺位与各自内容，只有后份核实并且前份有反证，才支持「只有后者是真的」。数值上限示例核对同一笔款项、同一单位及恰好等于上限的情形。[完整关口审计](../experiments/results/logic-checkpoint-dev106.json)

100% 的分母是这批冻结语料与所载上下文。固定词量使用另一套 69,000 项参照。最后一批读法没有改变两个词表。[两项指标和原始数据](../experiments/results/language-summary-dev106.json)

距 40% 词量关口还需 6,687 项。本次中文名词初筛扣除历史暂缓及繁简词形冲突后，留下 4,368 条待审候选。即使全部通过，仍需至少另审 2,319 个条目；可以从已固定来源的待译义项着手。[分流及计数](../experiments/results/volume-screen-dev106.json)

## dev107 增加 974 个词义

分片合并 1,041 条审读记录，收录 197 个有现成中文映射的名词、696 个补译名词和 81 个补译动作，词量达到 21,887/69,000。暂缓 67 条，包括指巴基斯坦货币却只写「卢比」的名称，以及与已有「传福音」「主旋翼」重叠的读法。[入库记录](../experiments/results/lexicon-admission-dev107.json)

审词输入采用批内参考共用和行号替代长编号。同一本地分词器下，输入由 478,007 降到 347,455 Token，原候选和近义引用均可还原。原速猫声试验进一步核对「语境同义词」；装箱用法有明确的互换证据时返回支持，程序归档的证据须在自己的语境下判断。[审词回放](../experiments/results/lexical-repack-dev107.json) · [猫声问答](../experiments/results/synonym-scope-dev107.json)

使用同一固定英文词源补充了 6,900 个待译义项，已排除旧候选队列、入库词和历史暂缓的重复来源。该队列可继续拆分审读，候选先通过命名、去重和收发验收再计入词量。[候选与来源](../experiments/results/translation-queue-dev107.json)

## 用脚本分包和续审译词

`experiments/translation_review.py` 给每包分配可复算的编号。模型读取 `requests.jsonl` 每行的 `prompt`。同包的上位词释义及中文参考共用一份，词义编号和与原队列的对应关系留在本地清单。候选的原义和完整上位词记录都可逐条还原。模型按包号和从零开始的行号回复，名词的 `approve` 行依次提供行号、中文词、释义和近义区分，动词另附 `agent` 或 `agent,patient`。`hold` 行提供行号和暂缓原因。

```sh
python experiments/translation_review.py prepare runs/language-dev107/next-translations.jsonl --baseline dev107 --out runs/review-batch --report runs/review-batch/budget.json --tokenizer /path/to/tokenizer.json --max-input-tokens 1800
python experiments/translation_review.py stage runs/language-dev107/next-translations.jsonl --plan runs/review-batch/plan.json --responses runs/review-batch/replies.jsonl --out runs/review-batch/staged
```

继续分包时，给 `prepare` 加 `--resume-plan runs/review-batch/plan.json --resume-response runs/review-batch/replies.jsonl`，并为续批使用另一个 `--out`。最后给 `stage` 传入每份 `--plan` 和每份 `--responses`。脚本核对队列和词表快照，防止串包、重复决定及同名条目。输出 `batch.json` 可交给 `admit_lexical_batch.py` 预检。只有通过独立入库、发音回读和全表核验后才增加固定词量。

6,900 条候选分成 308 包。同一本地分词器计数，逐行源 JSON 为 1,325,202 Token，紧凑行数组为 617,890，共享上位词的实际审读包为 533,943，每包最多 1,800。对 777 个历史审读决定回放，续批绕过 565 个已决定的词义，输入从整批重发的 67,415 降到 19,940 Token，最后恢复的 777 条记录逐字段相同。统计口径是本地文本输入。[全量预算](../experiments/results/translation-review-budget-dev107.json) · [续审回放](../experiments/results/translation-review-replay-dev107.json)

## dev108 批量审读与去重

固定词量达到 **22,584 / 69,000（32.73%）**，新增 697 个通过词源校验和近义审查的固定名词。下一次全表复核在 27,600 项，差 5,016 项。冻结逻辑用例用于监测已覆盖的表达，词量用于对照选定的词典基准。[入库凭据](../experiments/results/lexicon-admission-dev108.json) · [两项进度原始数据](../experiments/results/language-summary-dev108.json)

四个分片共 1,392 个候选，分成 86 包。同一个本地分词器用于两种输入，逐项源 JSON 的输入为 295,804 Token，共享上位词的输入为 147,823，节省 50.03%。这是审读提示词的离线估算。延后项保留原记录，下一批可以接着审。[第一份分片预算](../runs/language-dev108/review-a/budget.json) · [合并预审](../experiments/results/editorial-staging-dev108.json)

`stage --hold-conflicts` 可保留发生词源或简繁词形冲突的候选和理由，并交付同包中其余有效候选。近义检查使用下面的可复用命令。高相似度的词由审读者核对边界，例如「电热烤盘」和已收录的「电烤盘」。[近邻记录](../experiments/results/lexical-near-pairs-dev108.json)

```sh
python experiments/review_lexical_neighbors.py runs/language-dev108/review.jsonl --packet-report experiments/results/editorial-packets-dev108.json --report experiments/results/lexical-near-pairs-dev108.json
python experiments/admit_lexical_batch.py runs/language-dev108/staged/admission-batch.json --accept
```

词表基线升级后，可用 `prepare --baseline dev108 --resume-stage experiments/results/editorial-staging-dev108.json` 继续同一源队列。脚本根据队列哈希校验旧暂缓和冲突，避免重复消耗审读输入。这次续审跳过 1,010 条已有决定的候选，为剩余 5,890 条生成 258 包。[续批预算](../experiments/results/translation-review-next-dev108.json)
