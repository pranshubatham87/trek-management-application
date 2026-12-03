def test_liveness_and_readiness(client):
    assert client.get('/health/live').status_code == 200
    assert client.get('/health/ready').status_code == 200


def test_metrics_endpoint(client):
    response = client.get('/metrics')

    assert response.status_code == 200
    assert 'text/plain' in response.content_type
