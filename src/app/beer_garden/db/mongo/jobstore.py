# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timezone

from apscheduler.job import Job as APJob
from apscheduler.jobstores.base import BaseJobStore
from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger as APInterval
from brewtils.models import Job
from bson import ObjectId

from beer_garden.db.mongo.api import (
    delete,
    delete_many,
    modify,
    query,
    query_unique,
)

logger = logging.getLogger(__name__)


def get_job_store():

    return MongoJobStore()


class IntervalTrigger(APInterval):
    """Beergarden implementation of an apscheduler IntervalTrigger"""

    def __init__(self, *args, **kwargs):
        self.reschedule_on_finish = kwargs.pop("reschedule_on_finish", False)
        super(IntervalTrigger, self).__init__(*args, **kwargs)


class FileTrigger(BaseTrigger):
    """Beergarden implementation of File Trigger"""

    def __init__(self, *args, **kwargs):
        self.pattern = kwargs.pop("pattern", False)
        self.path = kwargs.pop("path", False)
        self.recursive = kwargs.pop("recursive", False)
        self.create = kwargs.pop("create", False)
        self.modify = kwargs.pop("modify", False)
        self.move = kwargs.pop("move", False)
        self.delete = kwargs.pop("delete", False)
        super(FileTrigger, self).__init__(*args, **kwargs)

    def get_next_fire_time(self, previous_fire_time, now):
        return super().get_next_fire_time(previous_fire_time, now)


def localize_datetime(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


def construct_trigger(trigger_type: str, bg_trigger) -> BaseTrigger:
    """Convert a Beergarden trigger to an APScheduler one."""
    if trigger_type == "date":
        return DateTrigger(**bg_trigger.scheduler_kwargs)
    elif trigger_type == "interval":
        return IntervalTrigger(**bg_trigger.scheduler_kwargs)
    elif trigger_type == "cron":
        return CronTrigger(**bg_trigger.scheduler_kwargs)
    elif trigger_type == "file":
        return FileTrigger(**bg_trigger.scheduler_kwargs)
    else:
        raise ValueError("Trigger type %s not supported by APScheduler" % trigger_type)


def construct_job(job: Job, scheduler, alias="beer_garden"):
    """Convert a Beergarden job to an APScheduler one."""
    if job is None:
        return None

    trigger = construct_trigger(job.trigger_type, job.trigger)
    next_run_time = localize_datetime(job.next_run_time) if job.next_run_time else None

    ap_job = APJob.__new__(APJob)
    ap_job._scheduler = scheduler
    ap_job._jobstore_alias = alias
    ap_job.__setstate__(
        {
            "id": job.id,
            "func": "beer_garden.scheduler:run_job",
            "trigger": trigger,
            "executor": "default",
            "args": (),
            "kwargs": {"request_template": job.request_template, "job_id": job.id},
            "name": job.name,
            "misfire_grace_time": job.misfire_grace_time,
            "coalesce": job.coalesce,
            "max_instances": job.max_instances,
            "next_run_time": next_run_time,
        }
    )

    return ap_job


class MongoJobStore(BaseJobStore):
    def lookup_job(self, job_id):
        """Get job from mongo, convert it to an apscheduler Job.

        Args:
            job_id: The ID of the job to get.

        Returns:
            An apscheduler job or None.
        """
        return construct_job(query_unique(Job, id=job_id), self._scheduler, self._alias)

    def get_due_jobs(self, now):
        """Find due jobs and convert them to apscheduler jobs."""
        return self._get_jobs({"next_run_time": {"$lte": now}})

    def get_next_run_time(self):
        """Get the next run time as a localized datetime."""
        jobs = query(
            Job,
            raw_query={"next_run_time": {"$ne": None}},
            include_fields=["next_run_time"],
            order_by="next_run_time",
        )

        return None if not jobs else localize_datetime(jobs[0].next_run_time)

    def get_all_jobs(self):
        """Get all jobs in apscheduler speak."""
        return self._get_jobs()

    def add_job(self, job: APJob) -> None:
        """Just updates the next_run_time.

        Notes:
            The jobstore only needs to update the object that has already been saved to
            the database. It is slightly tricky to generate the ``next_run_time`` on the
             apscheduler job, so we just let the scheduler do it for us. After that, we
             update our job's next_run_time to be whatever the scheduler set.

        Args:
            job: The job from the scheduler
        """
        modify(
            Job,
            query={"_id": ObjectId(job.kwargs["job_id"])},
            next_run_time=job.next_run_time,
        )

    def update_job(self, job: APJob) -> None:
        """Update the next_run_time for the job."""

        modify(Job, query={"_id": ObjectId(job.id)}, next_run_time=job.next_run_time)

    def remove_job(self, job_id):
        """Remove job with the given ID."""
        delete(Job(id=job_id))

    def remove_all_jobs(self):
        """Remove all jobs."""
        delete_many(Job)

    def _get_jobs(self, conditions=None):
        jobs = []
        failed_jobs = []

        for job in query(Job, raw_query=conditions, order_by="next_run_time"):
            try:
                jobs.append(construct_job(job, self._scheduler, self._alias))
            except Exception as ex:
                failed_jobs.append(job)
                logger.exception(
                    f"Exception while restoring job {job.id}, about to remove: {ex}"
                )

        # Remove all the jobs we failed to restore
        for job in failed_jobs:
            delete(job)

        return jobs
