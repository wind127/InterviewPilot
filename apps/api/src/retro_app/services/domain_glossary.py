from __future__ import annotations

import re
from typing import Iterable

# 后端开发 + AI 应用方向术语词表（用于转写纠错与问答润色）。
# 说明：aliases 支持常见 ASR 同音/拼写误差，canonical 为最终标准写法。
TERM_ALIASES: dict[str, tuple[str, ...]] = {
    # 基础后端/中间件
    'MySQL': ('mysql', 'my sql', 'my-sql', '麦sql', '麦色ql'),
    'Redis': ('redis', 'reids', 'rediss', 'release', '瑞迪斯'),
    'Kafka': ('kafka', 'kafaka', 'kafak', '卡夫卡', '卡卡夫'),
    'RabbitMQ': ('rabbitmq', 'rabbit mq', '拉比mq'),
    'RocketMQ': ('rocketmq', 'rocket mq', '火箭mq'),
    'Nginx': ('nginx', 'engine x', '恩静克斯'),
    'Netty': ('netty', '耐提'),
    'gRPC': ('grpc', 'g rpc', 'g-rpc'),
    'WebSocket': ('websocket', 'web socket', 'ws长连接'),
    'RPC': ('rpc', 'r p c', '远程调用'),
    'Zeek': ('zeek', 'zeke', 'zick', '兹克', 'zic'),
    'Elasticsearch': ('elasticsearch', 'elastic search', 'es检索', 'elastic'),
    'ClickHouse': ('clickhouse', 'click house', 'ck数据库'),
    'ZooKeeper': ('zookeeper', 'zoo keeper', 'zk'),
    'etcd': ('etcd', 'etcd集群'),

    # Java / 并发 / JVM
    'HashMap': ('hashmap', 'hash map', '哈希map', '哈希表'),
    'ConcurrentHashMap': ('concurrenthashmap', 'concurrent hashmap', '并发hashmap'),
    'ThreadLocal': ('threadlocal', 'thread local'),
    '线程池': ('线程池', 'thread pool', 'threadpool'),
    '并发': ('并发', '并发量', '高并发'),
    '可重入锁': ('可重入锁', '重入锁', 'reentrantlock', 'reentrant lock'),
    '读写锁': ('读写锁', 'readwritelock', 'read write lock'),
    'CAS': ('cas', 'c a s', 'compare and swap', '比较并交换'),
    'AQS': ('aqs', 'a q s', 'abstract queued synchronizer'),
    'synchronized': ('synchronized', '同步关键字'),
    'volatile': ('volatile', '易失变量'),
    'JVM': ('jvm', 'java vm', 'j v m', 'java虚拟机'),
    'GC': ('gc', 'garbage collection', '垃圾回收'),
    'G1': ('g1', 'g one', 'g1gc'),
    'Full GC': ('full gc', 'fullgc'),

    # 系统设计 / 稳定性
    'QPS': ('qps', 'q p s', 'qps值', 'qps量'),
    'TPS': ('tps', 't p s'),
    '消息队列': ('消息队列', 'mq', 'message queue', '队列系统'),
    '幂等': ('幂等', 'idempotent', 'idempotency'),
    '分布式锁': ('分布式锁', 'distributed lock'),
    'Redisson': ('redisson', 'redis lock'),
    'Lua': ('lua', 'lua脚本', 'l u a'),
    '布隆过滤器': ('布隆过滤器', '布农棍女区', '不能过女气', '布隆过虑器', '布隆过滤其'),
    '缓存击穿': ('缓存击穿', '击穿问题'),
    '限流': ('限流', 'rate limit', 'rate limiter'),
    '熔断': ('熔断', 'circuit breaker'),
    '降级': ('降级', 'fallback strategy'),
    '链路追踪': ('链路追踪', 'trace', 'distributed tracing'),
    'Prometheus': ('prometheus', '普罗米修斯'),
    'Grafana': ('grafana', '格拉法纳'),

    # 数据库 / 存储
    '索引': ('索引', 'index'),
    'B+ 树': ('b+树', 'b+ tree', 'b plus tree', 'b树索引'),
    '事务': ('事务', 'transaction'),
    '回表': ('回表', '回表查询'),
    '分库分表': ('分库分表', 'sharding'),

    # 转写常见误词
    '数据流': ('数据流', '书记留', '书记牛', '数据牛', '数据扭', '数据留', '牛量'),
    '内存': ('内存', '类传', '内臣', '类层', '内层'),
    '查询': ('查询', '财心', '查心', '查詢', '查训', '查浔'),
    '识别': ('识别', '使编', '试编', '10边', '10别', '识编'),

    # AI / LLM / Agent
    'Agent': ('agent', 'agents', '智能体', '代理体'),
    'Transformer': ('transformer', 'transformers', '特兰斯福马', '变压器模型'),
    'Attention': ('attention', '注意力机制'),
    'Multi-Head Attention': ('multi head attention', 'multi-head attention', '多头注意力'),
    'KV Cache': ('kv cache', 'k v cache', '缓存kv'),
    'Token': ('token', 'tokens', '托肯', '词元'),
    'Prompt': ('prompt', '提示词', '提词'),
    'Embedding': ('embedding', 'embeddings', '向量化', '词嵌入'),
    'RAG': ('rag', 'r a g', '检索增强', 'retrieval augmented generation'),
    '向量数据库': ('向量数据库', 'vector db', 'vector database'),
    'Chroma': ('chroma', 'chroma db', '克罗马'),
    'MCP': ('mcp', 'm c p', '模型上下文协议'),
    'LoRA': ('lora', 'lo ra', '低秩适配'),
    'SFT': ('sft', '监督微调'),
    'RLHF': ('rlhf', '强化学习人类反馈'),
    'DPO': ('dpo', 'direct preference optimization'),
    'PPO': ('ppo', 'proximal policy optimization'),
    'vLLM': ('vllm', 'v llm'),
    'PagedAttention': ('pagedattention', 'paged attention', '分页注意力'),
    '量化': ('量化', 'quantization'),
    'INT8': ('int8', 'int 8'),
    'FP16': ('fp16', 'fp 16'),
}


def _build_alias_patterns() -> list[tuple[re.Pattern[str], str]]:
    rules: list[tuple[re.Pattern[str], str]] = []
    for canonical, aliases in TERM_ALIASES.items():
        for alias in aliases:
            alias = str(alias).strip()
            if not alias:
                continue
            # 英文术语使用字母数字边界，避免误替换单词中间片段。
            if re.fullmatch(r'[A-Za-z0-9 ._+-]+', alias):
                escaped = re.escape(alias)
                pattern = re.compile(rf'(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])', re.I)
            else:
                pattern = re.compile(re.escape(alias), re.I)
            rules.append((pattern, canonical))
    return rules


_ALIAS_PATTERNS = _build_alias_patterns()


def normalize_domain_terms(text: str) -> str:
    normalized = str(text or '')
    for pattern, canonical in _ALIAS_PATTERNS:
        normalized = pattern.sub(canonical, normalized)
    return normalized


def glossary_prompt_hint(max_items: int = 120) -> str:
    rows: list[str] = []
    for idx, (canonical, aliases) in enumerate(TERM_ALIASES.items(), start=1):
        if idx > max_items:
            break
        rows.append(f'{canonical}: {", ".join(aliases[:4])}')
    return '; '.join(rows)


def glossary_terms() -> Iterable[str]:
    return TERM_ALIASES.keys()
