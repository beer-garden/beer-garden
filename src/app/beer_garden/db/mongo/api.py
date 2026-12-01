# -*- coding: utf-8 -*-
import logging

logger = logging.getLogger(__name__)


def get_job_store():
    from beer_garden.db.mongo.jobstore import MongoJobStore

    return MongoJobStore()
