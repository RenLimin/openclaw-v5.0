"""
AI KB CLI main entry
"""
import click
import sys
import os
from typing import Optional
import json
import dataclasses

from ai_kb import AIKB
from ai_kb.api import AIKBService
from ai_kb.ingestion import IngestionPipeline
from ai_kb.template import TemplateManager


@click.group()
@click.option('--config', '-c', help='Configuration file path', default=None)
@click.pass_context
def cli(ctx, config):
    """AI Knowledge Base CLI"""
    ctx.ensure_object(dict)
    ctx.obj['config'] = config


# === Instance management ===

@cli.command(name='instance')
@click.argument('action', type=click.Choice(['create', 'list', 'show', 'delete', 'stats']))
@click.option('--code', '-i', help='Instance code')
@click.option('--name', '-n', help='Instance name')
@click.option('--template', '-t', help='Template to use for create')
@click.option('--description', '-d', help='Instance description')
@click.option('--db-path', help='Database path', default=None)
@click.pass_context
def instance(ctx, action, code, name, template, description, db_path):
    """Manage KB instances"""

    if action == 'create':
        if not code or not name or not template:
            click.echo("Error: code, name, template are required for create")
            sys.exit(1)

        if not db_path:
            # Default: ./data/{code}.db
            db_path = f"./data/{code}.db"

        # Ensure directory exists
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        kb = AIKB(db_path)
        kb.init_db()
        tm = TemplateManager(kb)
        domain_id = tm.create_instance_from_template(
            template,
            code,
            name,
            description
        )
        click.echo(f"Created instance {code} with domain ID {domain_id} at {db_path}")

    elif action == 'list':
        # TODO: implement
        click.echo("list instances not implemented yet")

    elif action == 'show':
        # TODO: implement
        click.echo("show instance not implemented yet")

    elif action == 'delete':
        # TODO: implement
        click.echo("delete instance not implemented yet")

    elif action == 'stats':
        if not code or not db_path:
            click.echo("Error: code and db-path required")
            sys.exit(1)
        service = AIKBService(db_path, code)
        stats = service.stats()
        click.echo(json.dumps(stats, indent=2))


# === Ingestion ===

@cli.command(name='ingest')
@click.argument('action', type=click.Choice(['upload', 'scan', 'tasks', 'status']))
@click.option('--db-path', help='Database path', required=True)
@click.option('--domain-code', '-d', help='Domain code', required=True)
@click.option('--file', '-f', help='File to upload', default=None)
@click.option('--dir', '-D', help='Directory to scan', default=None)
@click.option('--collection-id', '-c', help='Collection ID to ingest into', default=None)
def ingest(action, db_path, domain_code, file, dir, collection_id):
    """Document ingestion operations"""
    kb = AIKB(db_path)
    kb.connect()

    # Get domain id
    cursor = kb.execute("SELECT id FROM domain WHERE code = ?", (domain_code,))
    row = cursor.fetchone()
    if not row:
        click.echo(f"Error: domain {domain_code} not found")
        sys.exit(1)
    domain_id = row[0]

    pipeline = IngestionPipeline(kb)

    if action == 'upload':
        if not file:
            click.echo("Error: file required for upload")
            sys.exit(1)
        result = pipeline.ingest_single_file(
            domain_id,
            file,
            collection_id=collection_id
        )
        click.echo(json.dumps({
            "success": result.success,
            "doc_id": result.doc_id,
            "chunks_created": result.chunks_created,
            "quality_score": result.quality_score,
            "issues": result.issues,
            "error": result.error
        }, indent=2))

    elif action == 'scan':
        if not dir:
            click.echo("Error: directory required for scan")
            sys.exit(1)
        result = pipeline.scan_directory(
            domain_id,
            dir,
            collection_id=collection_id,
            on_result=lambda path, res: click.echo(f"{path}: {'OK' if res.success else f'FAILED - {res.error}'}")
        )
        # scan_directory returns nested IngestionResult dataclasses; convert before JSON
        serializable = dict(result)
        serializable["results"] = {
            path: dataclasses.asdict(res) for path, res in result.get("results", {}).items()
        }
        click.echo(json.dumps(serializable, indent=2, ensure_ascii=False))

    elif action == 'tasks':
        # TODO: implement
        click.echo("list tasks not implemented yet")

    elif action == 'status':
        # TODO: implement
        click.echo("task status not implemented yet")


# === Query ===

@cli.command(name='query')
@click.argument('question')
@click.option('--db-path', help='Database path', required=True)
@click.option('--domain-code', '-d', help='Domain code', required=True)
@click.option('--top-k', '-k', help='Number of results', default=5)
@click.option('--format', '-f', type=click.Choice(['json', 'markdown']), default='markdown')
@click.option('--include-expired', help='Include expired entities', is_flag=True)
@click.option('--use-graph', help='Use GraphRAG enhanced search', is_flag=True)
@click.option('--start-entity', help='Starting entity name for graph expansion')
@click.option('--cross-domain', help='Cross-domain graph search (requires --use-graph + --start-entity)', is_flag=True)
def query(question, db_path, domain_code, top_k, format, include_expired,
          use_graph, start_entity, cross_domain):
    """Query the knowledge base"""
    service = AIKBService(db_path, domain_code, include_expired=include_expired)
    result = service.query(question, top_k=top_k, format=format,
                           use_graph=use_graph, start_entity=start_entity,
                           cross_domain=cross_domain)
    if format == 'markdown':
        click.echo(result.get('markdown', json.dumps(result, indent=2)))
    else:
        click.echo(json.dumps(result, indent=2))


# === Entity management ===

@cli.command(name='entity')
@click.argument('action', type=click.Choice(['list', 'show', 'expire']))
@click.option('--db-path', help='Database path', required=True)
@click.option('--domain-code', '-d', help='Domain code', required=True)
@click.option('--id', '-i', help='Entity ID', type=int, default=None)
@click.option('--collection-id', '-c', help='Collection ID', type=int, default=None)
@click.option('--status', '-s', help='Filter by status', default=None)
def entity(action, db_path, domain_code, id, collection_id, status):
    """Entity management operations"""
    service = AIKBService(db_path, domain_code)

    if action == 'list':
        entities = service.list_entities(collection_id, status)
        click.echo(json.dumps(entities, indent=2))

    elif action == 'show':
        if not id:
            click.echo("Error: entity id required")
            sys.exit(1)
        ent = service.get_entity(id)
        click.echo(json.dumps(ent, indent=2))

    elif action == 'expire':
        if not id:
            click.echo("Error: entity id required")
            sys.exit(1)
        result = service.mark_entity_expired(id)
        click.echo(json.dumps(result, indent=2))


# === Feedback management ===

@cli.command(name='feedback')
@click.argument('action', type=click.Choice(['submit', 'stats', 'list-low', 'report']))
@click.option('--db-path', help='Database path', required=True)
@click.option('--domain-code', '-d', help='Domain code', required=True)
@click.option('--query', help='Query text', default=None)
@click.option('--type', 'feedback_type', type=click.Choice(['useful', 'not_useful', 'incorrect']), default=None)
@click.option('--entity-id', type=int, default=None)
@click.option('--doc-id', type=int, default=None)
@click.option('--answer', help='Answer text being rated (O6)', default=None)
@click.option('--comment', help='Free-text remark / 备注 (O6)', default=None)
@click.option('--user', 'user_id', help='Reviewer id (O6)', default=None)
@click.option('--threshold', help='Negative feedback threshold', default=1)
@click.option('--detail-limit', type=int, default=50)
def feedback(action, db_path, domain_code, query, feedback_type, entity_id,
             doc_id, answer, comment, user_id, threshold, detail_limit):
    """Feedback management (O6: submit 全字段 + report 优化需求清单)"""
    service = AIKBService(db_path, domain_code)
    # O6 migration v19：确保 kb_feedback.domain_id 存在（additive 幂等）
    service.kb.init_feedback_domain_column()

    if action == 'submit':
        if not query or not feedback_type:
            click.echo("Error: query and feedback-type required")
            sys.exit(1)
        result = service.add_feedback(
            query, feedback_type, answer_text=answer,
            feedback_comment=comment, entity_id=entity_id, doc_id=doc_id,
            user_id=user_id,
        )
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))

    elif action == 'stats':
        if not entity_id:
            click.echo("Error: entity-id required")
            sys.exit(1)
        result = service.get_entity_feedback_stats(entity_id)
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))

    elif action == 'list-low':
        result = service.list_low_score_knowledge(threshold)
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))

    elif action == 'report':
        from ai_kb.feedback_report import build_optimization_report
        result = build_optimization_report(
            service.kb, service.domain_id,
            threshold=int(threshold), detail_limit=detail_limit,
        )
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))


# === Template management ===

@cli.command(name='template')
@click.argument('action', type=click.Choice(['list', 'show', 'create']))
@click.option('--db-path', help='Database path', required=True)
@click.option('--id', help='Template ID', default=None)
@click.option('--file', '-f', help='YAML template file to create/update', default=None)
def template(action, db_path, id, file):
    """Template management"""
    kb = AIKB(db_path)
    kb.connect()
    tm = TemplateManager(kb)

    if action == 'list':
        templates = tm.list_templates()
        result = [t.to_dict() for t in templates]
        click.echo(json.dumps(result, indent=2))

    elif action == 'show':
        if not id:
            click.echo("Error: template id required")
            sys.exit(1)
        t = tm.get_template(id)
        if not t:
            click.echo(f"Template {id} not found")
            sys.exit(1)
        click.echo(json.dumps(t.to_dict(), indent=2))

    elif action == 'create':
        if not file or not os.path.exists(file):
            click.echo("Error: valid template file required")
            sys.exit(1)
        with open(file, 'r') as f:
            yaml_content = f.read()
        template_id = os.path.splitext(os.path.basename(file))[0]
        if id:
            template_id = id
        t = Template.from_yaml(template_id, yaml_content)
        tm.save_template(t)
        click.echo(f"Saved template {template_id} version {t.version}")


# === Health ===

@cli.command()
@click.option('--db-path', help='Database path', required=True)
def health(db_path):
    """Check database health"""
    try:
        kb = AIKB(db_path)
        kb.connect()
        version = kb.get_current_migration_version()
        click.echo(f"OK: database connected, current migration version {version}")
    except Exception as e:
        click.echo(f"FAILED: {e}")
        sys.exit(1)


# === Serve ===

@cli.command()
@click.option('--host', default='0.0.0.0', help='Host to bind')
@click.option('--port', default=8000, help='Port to bind')
@click.option('--config', help='Config file path', required=True)
def serve(host, port, config):
    """Start REST API server"""
    # Import here to avoid circular imports
    from api.server import run_server  # REST server lives in top-level api/ package
    run_server(host, port, config)


# === business-ontology O1: object/link type schema ===

@cli.group(name='ontology-schema')
def ontology_schema_group():
    """受控对象模型注册（Object/Link Type Registry）"""


@ontology_schema_group.command(name='validate')
@click.option('--file', '-f', 'schema_file', default=None,
              help='ontology_schema.yaml 路径（默认组件内置）')
def ontology_schema_validate(schema_file):
    """校验 schema 文件自洽（类型互引/枚举/幂等键）"""
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH, SchemaError
    path = schema_file or DEFAULT_SCHEMA_PATH
    try:
        reg = ObjectRegistry.from_file(path)
    except (SchemaError, Exception) as e:  # noqa: BLE001
        click.echo(f"INVALID: {e}")
        sys.exit(1)
    no = len(reg.list_object_types())
    nl = len(reg.list_link_types())
    click.echo(f"VALID: {no} object types, {nl} link types ({path})")


@ontology_schema_group.command(name='list')
@click.option('--kind', type=click.Choice(['object', 'link', 'all']), default='all')
@click.option('--business-only', is_flag=True, help='排除 L2 语料对象')
@click.option('--file', '-f', 'schema_file', default=None)
def ontology_schema_list(kind, business_only, schema_file):
    """列出已注册类型"""
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    reg = ObjectRegistry.from_file(schema_file or DEFAULT_SCHEMA_PATH)
    if kind in ('object', 'all'):
        click.echo("OBJECT TYPES:")
        for ot in reg.list_object_types(include_corpus=not business_only):
            click.echo(f"  [{ot.status}] {ot.code:18s} domain={ot.domain:9s} "
                       f"src={ot.authoritative_source} props={list(ot.properties)}")
    if kind in ('link', 'all'):
        click.echo("LINK TYPES:")
        for lt in reg.list_link_types():
            pairs = ", ".join(f"{p.subject}->{p.object}" for p in lt.pairs)
            click.echo(f"  [{lt.status}] {lt.code:15s} {lt.cardinality:12s} {pairs}")


@ontology_schema_group.command(name='whitelist')
@click.option('--file', '-f', 'schema_file', default=None)
def ontology_schema_whitelist(schema_file):
    """导出 IdentityService 用的 domain->object_type 封闭世界白名单（JSON）"""
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    reg = ObjectRegistry.from_file(schema_file or DEFAULT_SCHEMA_PATH)
    wl = {d: sorted(s) for d, s in reg.operational_whitelist().items()}
    click.echo(json.dumps(wl, ensure_ascii=False, indent=2))


@ontology_schema_group.command(name='export')
@click.option('--format', 'fmt', type=click.Choice(['json', 'yaml']), default='json')
@click.option('--file', '-f', 'schema_file', default=None)
def ontology_schema_export(fmt, schema_file):
    """导出当前注册表（供审计）"""
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    reg = ObjectRegistry.from_file(schema_file or DEFAULT_SCHEMA_PATH)
    objs = [vars(o) for o in reg.list_object_types()]
    links = []
    for lt in reg.list_link_types():
        d = vars(lt).copy()
        d["pairs"] = [vars(p) for p in lt.pairs]
        links.append(d)
    payload = {
        "version": reg.schema.version,
        "object_types": objs,
        "link_types": links,
    }
    if fmt == 'json':
        click.echo(json.dumps(payload, ensure_ascii=False, indent=2, default=tuple))
    else:
        import yaml as _yaml
        click.echo(_yaml.safe_dump(payload, allow_unicode=True, sort_keys=False))


# === business-ontology O2: objectify pipeline (stage -> confirm/reject) ===

def _objectify_ctx(db_path, domain_code):
    """打开实例库（幂等建表）+ 解析 domain_id + 装配 registry。"""
    from ai_kb import AIKB
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    db = AIKB(db_path)
    db.init_db()  # 核心表
    db.init_object_candidate_tables()  # O2：幂等建 obj_candidate / migration v16
    db.init_entity_scoped_identity()    # O4.5 migration v18
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    row = db.execute("SELECT id FROM domain WHERE code=?", (domain_code,)).fetchone()
    if row is None:
        raise click.ClickException(f"domain 不存在：{domain_code}（请先 instance/domain 创建）")
    return db, reg, row["id"]


@cli.group(name='objectify')
def objectify_group():
    """对象化管线：候选 stage/confirm/reject/list（business-ontology O2）"""


@objectify_group.command(name='stage')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--type', 'object_type', required=True, help='已注册 object_type，如 project')
@click.option('--key', 'object_key', required=True, help='身份键值，如项目编号')
@click.option('--name', 'display_name', required=True)
@click.option('--attr', 'attrs', multiple=True, help='key=value，可重复')
@click.option('--evidence-json', required=True, help='溯源 JSON，至少含 source')
@click.option('--source-doc-id', type=int, default=None)
@click.option('--proposer', default='manual')
@click.option('--status', 'instance_status', default='active', help='实例状态')
def objectify_stage(db_path, domain_code, object_type, object_key, display_name,
                    attrs, evidence_json, source_doc_id, proposer, instance_status):
    """提出候选（pending，fail-closed 校验）"""
    from ai_kb.ontology.objectify import stage_candidate, ObjectifyError
    from ai_kb.ontology.object_registry import RegistryError
    parsed = {}
    for kv in attrs:
        if '=' not in kv:
            raise click.ClickException(f"--attr 须为 key=value：{kv}")
        k, v = kv.split('=', 1)
        parsed[k] = v
    try:
        evidence = json.loads(evidence_json)
    except json.JSONDecodeError as e:
        raise click.ClickException(f"--evidence-json 非法 JSON：{e}")
    db, reg, domain_id = _objectify_ctx(db_path, domain_code)
    try:
        cid = stage_candidate(
            db, reg, domain_id=domain_id, object_type=object_type,
            object_key=object_key, display_name=display_name, attrs=parsed,
            evidence=evidence, source_doc_id=source_doc_id, proposer=proposer,
            instance_status=instance_status,
        )
    except (RegistryError, ObjectifyError) as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"staged": True, "candidate_id": cid,
                           "object_type": object_type, "object_key": object_key},
                          ensure_ascii=False))


@objectify_group.command(name='list')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--status', type=click.Choice(['pending', 'confirmed', 'rejected']),
              default=None)
def objectify_list(db_path, domain_code, status):
    """列出候选（确认队列）"""
    from ai_kb.ontology.objectify import list_candidates
    db, reg, domain_id = _objectify_ctx(db_path, domain_code)
    rows = list_candidates(db, domain_id=domain_id, status=status)
    click.echo(json.dumps(rows, ensure_ascii=False, indent=2))


@objectify_group.command(name='confirm')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--id', 'candidate_id', type=int, required=True)
@click.option('--by', 'confirmed_by', required=True)
def objectify_confirm(db_path, domain_code, candidate_id, confirmed_by):
    """确认候选 → 落正式对象（幂等）"""
    from ai_kb.ontology.objectify import confirm_candidate, ObjectifyError
    from ai_kb.ontology.object_registry import RegistryError
    db, reg, domain_id = _objectify_ctx(db_path, domain_code)
    try:
        out = confirm_candidate(db, reg, domain_id=domain_id,
                                candidate_id=candidate_id, confirmed_by=confirmed_by)
    except (RegistryError, ObjectifyError) as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"confirmed": True, **out}, ensure_ascii=False))


@objectify_group.command(name='reject')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--id', 'candidate_id', type=int, required=True)
@click.option('--by', 'rejected_by', required=True)
@click.option('--reason', required=True)
def objectify_reject(db_path, domain_code, candidate_id, rejected_by, reason):
    """驳回候选"""
    from ai_kb.ontology.objectify import reject_candidate, ObjectifyError
    db, reg, domain_id = _objectify_ctx(db_path, domain_code)
    try:
        reject_candidate(db, domain_id=domain_id, candidate_id=candidate_id,
                         rejected_by=rejected_by, reason=reason)
    except ObjectifyError as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"rejected": True, "candidate_id": candidate_id},
                          ensure_ascii=False))


# === business-ontology O3: linkify pipeline (stage -> confirm/reject) ===

def _linkify_ctx(db_path):
    """打开实例库（幂等建表）+ 装配 registry。link 可跨 domain，无需 domain_code。"""
    from ai_kb import AIKB
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    db = AIKB(db_path)
    db.init_db()  # 核心表
    db.init_link_candidate_tables()  # O3：幂等建 link_candidate / migration v17
    db.init_entity_scoped_identity()    # O4.5 migration v18
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    return db, reg


@cli.group(name='linkify')
def linkify_group():
    """跨域类型化 Link 管线：候选 stage/confirm/reject/list（business-ontology O3）"""


@linkify_group.command(name='stage')
@click.option('--db-path', required=True)
@click.option('--subject-domain', required=True, help='主体 domain code')
@click.option('--subject-type', required=True, help='主体 object_type（已注册）')
@click.option('--subject-key', required=True, help='主体对象身份键值')
@click.option('--relation', 'relation_type', required=True, help='link_type（已注册）')
@click.option('--object-domain', required=True, help='客体 domain code')
@click.option('--object-type', required=True, help='客体 object_type（已注册）')
@click.option('--object-key', required=True, help='客体对象身份键值')
@click.option('--evidence-json', required=True, help='溯源 JSON，至少含 source')
@click.option('--proposer', default='manual')
def linkify_stage(db_path, subject_domain, subject_type, subject_key,
                  relation_type, object_domain, object_type, object_key,
                  evidence_json, proposer):
    """提出 link 候选（pending，fail-closed 校验）"""
    from ai_kb.ontology.linkify import stage_link, LinkifyError
    from ai_kb.ontology.object_registry import RegistryError
    try:
        evidence = json.loads(evidence_json)
    except json.JSONDecodeError as e:
        raise click.ClickException(f"--evidence-json 非法 JSON：{e}")
    db, reg = _linkify_ctx(db_path)
    def _dom(code):
        row = db.execute("SELECT id FROM domain WHERE code=?", (code,)).fetchone()
        if row is None:
            raise click.ClickException(f"domain 不存在：{code}")
        return row["id"]
    try:
        cid = stage_link(
            db, reg,
            subject={"domain_id": _dom(subject_domain), "type": subject_type,
                     "key": subject_key},
            relation_type=relation_type,
            object={"domain_id": _dom(object_domain), "type": object_type,
                    "key": object_key},
            evidence=evidence, proposer=proposer,
        )
    except (RegistryError, LinkifyError) as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"staged": True, "candidate_id": cid,
                           "relation_type": relation_type,
                           "subject_key": subject_key, "object_key": object_key},
                          ensure_ascii=False))


@linkify_group.command(name='list')
@click.option('--db-path', required=True)
@click.option('--status', type=click.Choice(['pending', 'confirmed', 'rejected']),
              default=None)
def linkify_list(db_path, status):
    """列出 link 候选（确认队列）"""
    from ai_kb.ontology.linkify import list_links
    db, reg = _linkify_ctx(db_path)
    rows = list_links(db, status=status)
    click.echo(json.dumps(rows, ensure_ascii=False, indent=2))


@linkify_group.command(name='confirm')
@click.option('--db-path', required=True)
@click.option('--id', 'candidate_id', type=int, required=True)
@click.option('--by', 'confirmed_by', required=True)
def linkify_confirm(db_path, candidate_id, confirmed_by):
    """确认 link 候选 → 幂等落 kb_relation（去重防重复边）"""
    from ai_kb.ontology.linkify import confirm_link, LinkifyError
    from ai_kb.ontology.object_registry import RegistryError
    db, reg = _linkify_ctx(db_path)
    try:
        out = confirm_link(db, reg, candidate_id=candidate_id,
                           confirmed_by=confirmed_by)
    except (RegistryError, LinkifyError) as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"confirmed": True, **out}, ensure_ascii=False))


@linkify_group.command(name='reject')
@click.option('--db-path', required=True)
@click.option('--id', 'candidate_id', type=int, required=True)
@click.option('--by', 'rejected_by', required=True)
@click.option('--reason', required=True)
def linkify_reject(db_path, candidate_id, rejected_by, reason):
    """驳回 link 候选（不落边）"""
    from ai_kb.ontology.linkify import reject_link, LinkifyError
    db, reg = _linkify_ctx(db_path)
    try:
        reject_link(db, candidate_id=candidate_id, rejected_by=rejected_by,
                    reason=reason)
    except LinkifyError as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps({"rejected": True, "candidate_id": candidate_id},
                          ensure_ascii=False))


# === business-ontology O4: auto-propose (machine proposes -> human confirms) ===

def _autopropose_ctx(db_path):
    """打开实例库（幂等建 O2/O3 staging 表）+ 装配 registry。"""
    from ai_kb import AIKB
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    db = AIKB(db_path)
    db.init_db()
    db.init_object_candidate_tables()  # O2 obj_candidate
    db.init_link_candidate_tables()    # O3 link_candidate
    db.init_entity_scoped_identity()    # O4.5 v18
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    return db, reg


def _resolve_domain_id(db, code):
    row = db.execute("SELECT id FROM domain WHERE code=?", (code,)).fetchone()
    if row is None:
        raise click.ClickException(f"domain 不存在：{code}")
    return row["id"]


@cli.group(name='autopropose')
def autopropose_group():
    """自动提议：机器产 pending 候选，人用 objectify/linkify confirm（O4）"""


@autopropose_group.command(name='links')
@click.option('--db-path', required=True)
@click.option('--doc-id', type=int, required=True, help='待扫描的 doc_asset id')
@click.option('--subject-domain', 'subject_domains', multiple=True,
              help='限定参与词典的 domain code（可重复；不给=全部域）')
@click.option('--proposer', default='auto')
def autopropose_links(db_path, doc_id, subject_domains, proposer):
    """扫描档案各 chunk，共现对象 + 命中注册 pair → 提议 pending link"""
    from ai_kb.ontology.auto_propose import propose_from_doc
    db, reg = _autopropose_ctx(db_path)
    domain_ids = [_resolve_domain_id(db, c) for c in subject_domains] or None
    try:
        rep = propose_from_doc(db, reg, doc_id=doc_id, domain_ids=domain_ids,
                               proposer=proposer)
    except ValueError as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps(rep, ensure_ascii=False, indent=2))


@autopropose_group.command(name='objects')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--type', 'object_type', required=True, help='已注册 object_type')
@click.option('--doc-id', type=int, required=True)
@click.option('--pattern', required=True, help=r'编号正则，如 P-\d{4}-\d+')
@click.option('--proposer', default='auto')
def autopropose_objects(db_path, domain_code, object_type, doc_id, pattern, proposer):
    """扫描档案，按编号正则抽疑似新对象 → 提议 pending object"""
    from ai_kb.ontology.auto_propose import propose_objects_from_text
    from ai_kb.ontology.object_registry import RegistryError
    db, reg = _autopropose_ctx(db_path)
    domain_id = _resolve_domain_id(db, domain_code)
    chunks = db.get_chunks_by_doc(doc_id, limit=10000)
    if not chunks:
        raise click.ClickException(f"doc {doc_id} 无 chunk")
    text = "\n".join(c["text"] for c in chunks)
    try:
        rep = propose_objects_from_text(
            db, reg, domain_id=domain_id, object_type=object_type, text=text,
            pattern=pattern, source=f"auto:doc{doc_id}", proposer=proposer,
        )
    except RegistryError as e:
        raise click.ClickException(str(e))
    click.echo(json.dumps(rep, ensure_ascii=False, indent=2))


# === business-ontology O4.5: authoritative source adapters (read L4 -> staging) ===

@cli.group(name='adapt')
def adapt_group():
    """权威源适配：只读外部权威库 → 产对象/link pending 候选（O4.5，人确认）"""


@adapt_group.command(name='product-kb')
@click.option('--source-db', required=True, help='L4 product_kb.db 路径（只读打开）')
@click.option('--db-path', required=True, help='目标 ai-kb 实例库')
@click.option('--phase', type=click.Choice(['objects', 'links', 'both']),
              default='objects', help='objects=产对象候选；links=端点须已确认；both=先对象后link')
@click.option('--dry-run', is_flag=True, help='只出报告，不写 staging')
def adapt_product_kb(source_db, db_path, phase, dry_run):
    """从 L4 product-kb 只读适配，产本体对象/link 候选（绝不自动确认）。"""
    from ai_kb import AIKB
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    from ai_kb.ontology.adapters.product_kb_source import ProductKBSource
    db = AIKB(db_path)
    db.init_db()
    db.init_object_candidate_tables()
    db.init_link_candidate_tables()
    db.init_entity_scoped_identity()
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    did = db.get_or_create_domain("Product", "product", "O4.5-adapt")
    src = ProductKBSource(source_db)
    try:
        out = {"phase": phase, "dry_run": dry_run}
        if phase in ("objects", "both"):
            out["objects"] = src.stage_object_candidates(
                db, reg, domain_id=did, dry_run=dry_run)
        if phase in ("links", "both"):
            out["links"] = src.stage_link_candidates(
                db, reg, domain_id=did, dry_run=dry_run)
    finally:
        src.close()  # 内含源库未变自检
    click.echo(json.dumps(out, ensure_ascii=False, indent=2))


# === business-ontology O5: entity -> ont_identity 投影 + 动作提案 ===

@cli.group(name='ontology')
def ontology_group():
    """O5 动作门禁复用：投影 reconcile + set_product_status 提案"""


@ontology_group.command(name='reconcile')
@click.option('--db-path', required=True, help='目标实例库')
@click.option('--domain-code', '-d', required=True)
@click.option('--dry-run', is_flag=True, help='只报告不写')
def ontology_reconcile(db_path, domain_code, dry_run):
    """把已确认 entity 幂等投影为 ont_identity（O5 方案 A）"""
    from ai_kb.ontology.projection import reconcile_identities
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    db = AIKB(db_path)
    db.init_db()
    db.init_ontology_identity_tables()
    db.init_entity_scoped_identity()
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)
    did = db.get_or_create_domain("Product", "product", "O5")
    if domain_code != "product":
        did = db.execute("SELECT id FROM domain WHERE code=?", (domain_code,)).fetchone()
        if did is None:
            raise click.ClickException(f"domain not found: {domain_code}")
        did = did["id"]
    out = reconcile_identities(db, reg, did, dry_run=dry_run)
    click.echo(json.dumps(out, ensure_ascii=False, indent=2))


@ontology_group.command(name='action')
@click.option('--db-path', required=True)
@click.option('--domain-code', '-d', required=True)
@click.option('--action', 'action_name', required=True, help='如 set_product_status')
@click.option('--object-ref', 'object_ref', required=True, help='canonical_key（产品 code）')
@click.option('--params-json', required=True, help='动作参数 JSON')
@click.option('--operator', required=True, help='操作者')
@click.option('--step', type=click.Choice(['propose', 'validate', 'review-commit']),
              default='propose')
@click.option('--reviewer', default=None)
@click.option('--idempotency-key', default=None)
def ontology_action(db_path, domain_code, action_name, object_ref, params_json,
                    operator, step, reviewer, idempotency_key):
    """对本体对象执行受治理动作（agent 可 propose/validate；commit 须 human）"""
    from ai_kb.ontology import ObjectRegistry, DEFAULT_SCHEMA_PATH
    from ai_kb.ontology import ProposalService, ActionRegistry, AssemblyGate
    from ai_kb.ontology.connectors import NullConnector
    db = AIKB(db_path)
    db.init_db()
    db.init_ontology_identity_tables()
    db.init_ontology_kinetic_tables()
    db.init_ontology_proposal_tables()
    db.init_ontology_saga_tables()
    db.init_entity_scoped_identity()
    reg = ObjectRegistry.from_file(DEFAULT_SCHEMA_PATH)

    did = db.execute("SELECT id FROM domain WHERE code=?", (domain_code,)).fetchone()
    if did is None:
        raise click.ClickException(f"domain not found: {domain_code}")
    did = did["id"]

    gate = AssemblyGate(open_by_default=False)
    ar = ActionRegistry(db, gate=gate)
    svc = ProposalService(db, ar, default_connector=NullConnector())
    try:
        params = json.loads(params_json)
    except json.JSONDecodeError as e:
        raise click.ClickException(f"--params-json 非法 JSON: {e}")

    if step == 'propose':
        out = svc.propose_action(
            did, action_name, [object_ref], params,
            caller_id=operator, caller_kind="agent",
            rationale="O5 CLI", idempotency_key=idempotency_key,
        )
    elif step == 'validate':
        pid = int(object_ref) if object_ref.isdigit() else None
        if pid is None:
            raise click.ClickException("validate 需传 --object-ref=<proposal_id>")
        out = svc.validate(pid, {
            "user_id": operator, "role": operator, "clearance": "internal",
        })
    else:  # review-commit：human 级动作，agent 审会被引擎拒
        pid = int(object_ref) if object_ref.isdigit() else None
        if pid is None:
            raise click.ClickException("review-commit 需传 --object-ref=<proposal_id>")
        out = svc.review(
            pid, "approve", reviewer or operator,
            reviewer_kind="human", auto_commit=True,
        )
    click.echo(json.dumps(out, ensure_ascii=False, indent=2))


def main():
    cli(obj={})


if __name__ == '__main__':
    main()
