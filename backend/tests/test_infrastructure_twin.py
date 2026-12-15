from conftest import call, account

def test_blueprint_versions_scope_and_simulation(owner):
    client=owner["client"]; pid=owner["pid"]
    base=f"/api/console/v1/projects/{pid}/infrastructure"
    graph={"resources":[{"id":"api","label":"API","kind":"compute","replicas":1,
           "service_ms":100,"hourly_microusd":100000}],"edges":[]}
    payload={"graph":graph,"expected_revision":0}
    response=call(client,"post",base+"/blueprints?environment=test",json=payload)
    assert response.status_code==201,response.text
    assert response.json()["revision"]==1
    assert call(client,"post",base+"/blueprints",json=payload).status_code==409
    graph["resources"][0]["replicas"]=2
    response=call(client,"post",base+"/blueprints",json={"graph":graph,"expected_revision":1})
    assert response.status_code==201,response.text
    assert response.json()["changes"]["modified"]==["api"]
    versions=client.get(base+"/blueprints").json()["items"]
    assert [v["revision"] for v in versions]==[2,1]
    assert versions[1]["graph"]["resources"][0]["replicas"]==1
    assert client.get(base+"/blueprints?environment=live").json()["items"]==[]
    response=call(client,"post",base+"/simulate",json={"graph":graph,"scenario":{"requests":3,"arrival_interval_ms":50}})
    assert response.status_code==200,response.text
    assert response.json()["p95_ms"]==100
    other,_=account(owner,email="outsider@example.com")
    assert other.get(base+"/blueprints").status_code==404
    assert call(other,"post",base+"/simulate",json={"graph":graph,"scenario":{}}).status_code==404
