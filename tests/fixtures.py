"""Minimal HAR fixture for tests."""

SAMPLE_HAR = {
    "log": {
        "version": "1.2",
        "entries": [
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/v1/users?page=1",
                    "headers": [
                        {"name": "Authorization", "value": "Bearer secret123"},
                        {"name": "User-Agent", "value": "Mozilla/5.0"},
                        {"name": "Accept", "value": "application/json"},
                    ],
                    "queryString": [{"name": "page", "value": "1"}],
                },
                "response": {
                    "status": 200,
                    "headers": [{"name": "content-type", "value": "application/json"}],
                    "content": {
                        "text": '{"users": [{"id": 1, "name": "Alice"}], "total": 1}',
                        "encoding": "",
                    },
                },
            },
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/v1/users/12345",
                    "headers": [
                        {"name": "Authorization", "value": "Bearer secret123"},
                        {"name": "User-Agent", "value": "Mozilla/5.0"},
                    ],
                },
                "response": {
                    "status": 200,
                    "headers": [{"name": "content-type", "value": "application/json"}],
                    "content": {"text": '{"id": 12345, "name": "Bob"}', "encoding": ""},
                },
            },
            {
                "request": {
                    "method": "POST",
                    "url": "https://api.example.com/v1/users",
                    "headers": [
                        {"name": "Authorization", "value": "Bearer secret123"},
                        {"name": "Content-Type", "value": "application/json"},
                    ],
                    "postData": {
                        "text": '{"name": "Charlie", "email": "charlie@example.com"}',
                    },
                },
                "response": {
                    "status": 201,
                    "headers": [{"name": "content-type", "value": "application/json"}],
                    "content": {"text": '{"id": 67890, "name": "Charlie"}', "encoding": ""},
                },
            },
            # Duplicate of the first request — should be deduplicated
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/v1/users?page=2",
                    "headers": [
                        {"name": "Authorization", "value": "Bearer secret123"},
                    ],
                },
                "response": {
                    "status": 200,
                    "headers": [{"name": "content-type", "value": "application/json"}],
                    "content": {"text": '{"users": []}', "encoding": ""},
                },
            },
        ]
    }
}
