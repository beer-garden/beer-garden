import os
import time
from datetime import datetime, timedelta, timezone

from brewtils.models import Replication

from beer_garden.db.mongo.api import get_db
from beer_garden.db.mongo.indexes import ensure_indexes
from beer_garden.db.mongo.schema import Replication as ReplicationSchema
from beer_garden.replication import (
    create_replication,
    get_replication_id,
    get_replications,
    update_replication,
)


class TestReplication(object):

    def test_get_replication_id(self):

        if "BG_REPLICATION_ID" in os.environ:
            del os.environ["BG_REPLICATION_ID"]

        replication_id = get_replication_id()

        assert replication_id == os.environ["BG_REPLICATION_ID"]

    def test_replication_expiration(self):
        ensure_indexes(ReplicationSchema)

        indexes = get_db()[ReplicationSchema.collection].index_information()

        assert "expires_at_index" in indexes

        create_replication(
            Replication(
                replication_id="1111",
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=100000),
            )
        )

        valid = False
        # Could take a few seconds for the TTL monitor to delete the expired replication
        for _ in range(10):
            if len(get_replications()) == 0:
                valid = True
                break
            time.sleep(1)

        assert valid

    def test_update_replication(self):
        replication = create_replication(
            Replication(
                replication_id="1111",
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=100),
            )
        )

        replication.replication_id = "2222"
        update_replication(replication)

        db_replications = get_replications()
        assert len(db_replications) == 1
        assert db_replications[0].replication_id == "2222"
