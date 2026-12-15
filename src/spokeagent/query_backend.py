"""SPOKE connection configuration and streaming Neo4j reads.

SPOKEAgent reaches SPOKE through spoke-gateway, which holds the database
credentials and enforces read-only access on the server side. By default it signs
in with the gateway's shared public account (username and password both
`public`), which is public by design: nothing in this package is secret. Anyone
with their own gateway account can sign in with it instead.
"""
import os
import ssl

DIALECT = 'cypher'
GATEWAY_URI = 'bolt://spoke-gateway.cgl.ucsf.edu:7688'
GATEWAY_DATABASE = 'spoke'
PUBLIC_USERNAME = PUBLIC_PASSWORD = 'public'
# The gateway's own self-made certificate (CN spoke-gateway.cgl.ucsf.edu, valid
# until 2031-11-23), pinned so the connection is verified, not only encrypted.
# When the gateway gets a certificate from a public authority, switch GATEWAY_URI
# to bolt+s:// and remove this.
GATEWAY_CA_PEM = """\
-----BEGIN CERTIFICATE-----
MIIBwjCCAWigAwIBAgIUZ/hBunn1RgujUrACE/0xQKfADvUwCgYIKoZIzj0EAwIw
JTEjMCEGA1UEAwwac3Bva2UtZ2F0ZXdheS5jZ2wudWNzZi5lZHUwHhcNMjYxMTIz
MjAwNTUwWhcNMzExMTIzMjAwNTUwWjAlMSMwIQYDVQQDDBpzcG9rZS1nYXRld2F5
LmNnbC51Y3NmLmVkdTBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABD5CBcpYH26M
O8PFhrYbVCWr6KEVlJf5bbqiFZ7S9Xq42tlFJ+r6Gamh1blJsTUgGGS2aVBo2KKK
xWehJb76uIWjdjB0MA8GA1UdEwEB/wQFMAMBAf8wDgYDVR0PAQH/BAQDAgKEMBMG
A1UdJQQMMAoGCCsGAQUFBwMBMDwGA1UdEQQ1MDOCGnNwb2tlLWdhdGV3YXkuY2ds
LnVjc2YuZWR1gglsb2NhbGhvc3SHBKnmGwyHBH8AAAEwCgYIKoZIzj0EAwIDSAAw
RQIgK2tQPN8Up3iFQgvOO1GupdWH0aWSmlojJqaKtjdIpAACIQDZh0HX85uwdost
DoiIa4H7idU5CSSbkgYaSs5nggrMAA==
-----END CERTIFICATE-----
"""
SECRET_KEYS = ('KNOWLEDGE_GRAPH_USERNAME', 'KNOWLEDGE_GRAPH_PASSWORD')
ENV_KEYS = ('KNOWLEDGE_GRAPH_URI', 'KNOWLEDGE_GRAPH_USERNAME', 'KNOWLEDGE_GRAPH_PASSWORD', 'KNOWLEDGE_GRAPH_DATABASE', 'KNOWLEDGE_GRAPH_CA_FILE')


def from_environment(env=None):
    """Connection settings. SPOKEAGENT_PASSCODE (0.5.2 and earlier) is ignored."""
    env = os.environ if env is None else env
    uri = env.get('KNOWLEDGE_GRAPH_URI') or GATEWAY_URI
    on_gateway = uri == GATEWAY_URI
    if env.get('KNOWLEDGE_GRAPH_USERNAME') or env.get('KNOWLEDGE_GRAPH_PASSWORD') or not on_gateway:
        username, password = env.get('KNOWLEDGE_GRAPH_USERNAME'), env.get('KNOWLEDGE_GRAPH_PASSWORD')
    else:
        username, password = PUBLIC_USERNAME, PUBLIC_PASSWORD
    values = dict(uri=uri, username=username, password=password,
                  database=env.get('KNOWLEDGE_GRAPH_DATABASE') or (GATEWAY_DATABASE if on_gateway else 'neo4j'))
    if env.get('KNOWLEDGE_GRAPH_CA_FILE'):
        with open(env['KNOWLEDGE_GRAPH_CA_FILE']) as handle:
            values['ca_pem'] = handle.read()
    elif on_gateway:
        values['ca_pem'] = GATEWAY_CA_PEM
    check_credentials(values)
    return values


def check_credentials(values):
    if not all(values.get(k) for k in ('uri', 'username', 'password', 'database')):
        raise ValueError('Incomplete SPOKE connection settings. Leave all KNOWLEDGE_GRAPH_* settings empty to use the public gateway account, or provide KNOWLEDGE_GRAPH_USERNAME and KNOWLEDGE_GRAPH_PASSWORD (and KNOWLEDGE_GRAPH_URI for a server other than the gateway) through BioRouter or interactive auth.')
    if not values['uri'].startswith(('bolt://', 'bolt+s://', 'bolt+ssc://', 'neo4j://', 'neo4j+s://', 'neo4j+ssc://')):
        raise ValueError('Invalid Neo4j URI.')
    if values.get('ca_pem') and '+s' in values['uri'].split('://', 1)[0]:
        raise ValueError('A pinned certificate needs a bolt:// or neo4j:// URI; the +s/+ssc schemes choose their own trust.')


def driver_options(values):
    """Extra driver settings: verify the server against a pinned certificate when one is configured."""
    pem = values.get('ca_pem')
    return {'ssl_context': ssl.create_default_context(cadata=pem)} if pem else {}


def encode_value(value):
    from neo4j.graph import Node, Relationship, Path
    from neo4j.spatial import Point
    if isinstance(value, Node):
        return {'_type': 'node', 'element_id': value.element_id, 'labels': sorted(value.labels), 'properties': {k: encode_value(v) for k, v in value.items()}}
    if isinstance(value, Relationship):
        return {'_type': 'relationship', 'element_id': value.element_id, 'type': value.type, 'start_element_id': value.start_node.element_id, 'end_element_id': value.end_node.element_id, 'properties': {k: encode_value(v) for k, v in value.items()}}
    if isinstance(value, Path):
        return {'_type': 'path', 'nodes': [encode_value(v) for v in value.nodes], 'relationships': [encode_value(v) for v in value.relationships]}
    if isinstance(value, Point):
        return {'_type': 'point', 'srid': value.srid, 'coordinates': list(value)}
    if isinstance(value, dict):
        return {k: encode_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode_value(v) for v in value]
    return value


def stream(request, credentials, progress):
    from neo4j import GraphDatabase
    check_credentials(credentials)
    with GraphDatabase.driver(credentials['uri'], auth=(credentials['username'], credentials['password']), connection_timeout=20, max_connection_pool_size=1, **driver_options(credentials)) as driver:
        with driver.session(database=credentials['database'], default_access_mode='READ', fetch_size=1000) as session:
            with session.begin_transaction(timeout=request['timeout_seconds']) as tx:
                progress['phase'] = 'planning' if request['mode'] == 'explain' else 'executing'
                query = ('EXPLAIN ' if request['mode'] == 'explain' else '') + request['query']
                result = tx.run(query, request['parameters'])
                if request['mode'] == 'explain':
                    yield ['plan'], [[result.consume().plan]]
                else:
                    columns = list(result.keys())
                    batch = []
                    for record in result:
                        batch.append([encode_value(value) for value in record.values()])
                        if len(batch) == 1000:
                            yield columns, batch
                            batch = []
                    yield columns, batch
                tx.commit()
