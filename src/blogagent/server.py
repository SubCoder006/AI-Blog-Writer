import logging

from blogagent.api import create_app
from blogagent.jobs import JobManager
from blogagent.service import Settings, make_runner

logging.basicConfig(level=logging.INFO)

settings = Settings.from_env()
app = create_app(JobManager(make_runner(settings)), settings)
