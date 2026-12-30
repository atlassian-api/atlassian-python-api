How to contribute
=================

You’re very welcome to make bug fixes or enhancements to this library.
This document lays out the guidelines for how to get those changes into
the main package repository. As it's a community project, we welcome all
contributions, whether they are small bug fixes or large new features.

Getting Started
---------------

* Fork_ repository
* Keep it sync_'ed while you are developing
* Install pyenv_
* For Jira and Assets, use Docker Compose as described below. For other
  products, use the SDK_ or an isolated sandbox for the affected API.
* `apt install libkrb5-dev`
* Install Kerberos Dependency:

::

   pip install -r requirements-dev.txt

* Start up related product:
    - Standalone product atlas-run-standalone_
    - For cloud product, just do registration
    - Atlassian SDK in Docker
        - Build the image
        ::

            make docker-atlassian-standalone

        - Run an Atlassian standalone product
        ::

            docker run -i -t -p 6990:6990 atlassian-sdk:latest atlas-run-standalone --product bamboo

* Run the quality checks with ``make qa`` or, with Docker, ``make docker-qa``.
* Send pull request

Running tests
-------------

Use ``make test`` for tests only or ``make lint`` for the static checks.
Both use tox 4. Pass pytest arguments with ``TEST_OPTS``, for example::

   make test TEST_OPTS="tests/test_jira.py -x"
   make test TEST_OPTS="tests/test_jira_version_creation.py --no-cov"

By default, ``make test`` writes ``coverage.xml`` and ``htmlcov/``.
With ``TEST_OPTS``, add ``--cov-report=html`` if you also want HTML.
To run a single test in your active environment without tox, use
``python -m pytest tests/test_jira.py -k test_delete_version``.

On GitHub Actions, each Python version publishes a JUnit report, including
when tests fail. Download the corresponding ``junit-<version>`` artifact
from the workflow run for up to seven days.

Testing a pull request against a product
----------------------------------------

``make test`` is offline. Its HTTP fixtures replace the requests transport.
Run live checks separately, not with ``make test TEST_OPTS="-m integration"``.
For API changes, reproduce the bug on the base revision, add a regression
case and run it on the PR revision. Report the product, version, command,
observed result and anything not tested. Do not attach credentials, license
keys, real customer data or complete HTTP logs.

Jira Data Center and Assets
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use Python, tox 4, make and a local Docker Engine with Compose v2.17 or
newer. Allocate at least 6 GiB to Docker. The initial download and setup
take several minutes. No existing Jira URL, account or database is used::

   make test-jira
   make test-jira TEST_OPTS="-k worklog -v"

Each run starts Jira Service Management Data Center 10.3.28 and PostgreSQL
16 in a unique Compose project. The setup wizard uses Atlassian's public
`three-hour Jira Service Desk host license`_ for testing. Internet access
to Docker Hub, PyPI and developer.atlassian.com is required. A missing
license or failed setup fails the job rather than skipping the tests.

Only Jira is published, on an ephemeral loopback port. The suite creates
its own admin, project, issues, filters, worklogs and Assets inventory.
It removes the containers and their volumes on success or failure. After
a hard kill, use only the project name printed by that run (``-s`` shows
it immediately) with ``docker compose ls`` and clean up that project::

   JIRA_DB_PASSWORD=unused docker compose -p <project-name> -f integration/compose.yml down -v

GitHub Actions runs this job once per PR, independently of the offline
Python matrix. The aggregate CI check requires both and the quality job.
The live JUnit artifact is named ``junit-jira-dc``.

.. _three-hour Jira Service Desk host license: https://developer.atlassian.com/platform/marketplace/timebomb-licenses-for-testing-server-apps/#data-center-host-product-licenses

Confluence Cloud
~~~~~~~~~~~~~~~~

Use a small non-production space with a published, indexed page titled
``AtlasRegressionPage``. On a trusted checkout only, export
``CONFLUENCE_URL`` (``https://<site>.atlassian.net``),
``CONFLUENCE_USERNAME``, ``CONFLUENCE_API_TOKEN`` and
``CONFLUENCE_SPACE_KEY`` in your shell. Run ``make test-confluence-cloud``.
This read-only suite checks space and page lookup and CQL search. It is
never run with repository secrets on fork PRs. Docker tests for Data Center
do not validate Cloud APIs.

.. _Fork: https://help.github.com/articles/fork-a-repo/
.. _sync: https://help.github.com/articles/syncing-a-fork/
.. _pyenv: https://amaral.northwestern.edu/resources/guides/pyenv-tutorial
.. _SDK: https://developer.atlassian.com/server/framework/atlassian-sdk/downloads/
.. _atlas-run-standalone: https://developer.atlassian.com/server/framework/atlassian-sdk/atlas-run-standalone/


Mandatory conditions
--------------------

1. If you adding new method - add description to docs
2. If you make changes in current methods - add changes to docs
3. If you sent the PR, please validate via black_

Please follow the code style in the docs.

.. _black:  https://black.readthedocs.io/en/stable/integrations/editors.html

Connect on Chat for any queries
---------------------------------

Please message on chat-group link present in `README.rst`_ badge for any queries.

.. _README.rst: README.rst


Before you raise a PR
---------------------

Create the **Commit Header** with the relevant Service Name pre-fixed, examples below,

* Jira: review user module           :heavy_check_mark:
* [Jira] Issues Move to Sprint       :heavy_check_mark:
* Confluence: update_page_property method     :heavy_check_mark:

An example of a commit message header,

* Addition of parameters for start & limit in the function of `get_all_project_issues`      :x:

could be better written as,

* [Jira] Project Issues parameter addition for start and limit      :heavy_check_mark:

with the commit body have a detail about where/what changes introduced.

This will help the reviewer or log-viewers to better identify what a particular commit is for.


Using your changes before they’re live
--------------------------------------

You may want to use the changes you’ve made to this library before the
merging/review process has been completed. To do this you can install it
into the global python environment by running this command from the top
level directory.

::

   pip install . --upgrade

Build and validate distributions before uploading them to PyPI.  Twine 6 or
newer is required because current setuptools releases generate Core Metadata
2.4, which older Twine versions cannot validate.

::

   python -m pip install --upgrade build "twine>=6.0.0"
   python -m build
   python -m twine check dist/*
   python -m twine upload dist/*

An alternative way you can use next command

::

   python3 -m pip install git+https://github.com/atlassian-api/atlassian-python-api.git


References
----------

All methods based on docs from: https://developer.atlassian.com/docs/

* Jira
    - `Jira Server`_
    - `Jira Cloud`_
* Jira Software
    - `Jira Software Server`_
    - `Jira Software Cloud`_
* Jira Service Desk
    - `Jira Service Desk Server`_
    - `Jira Service Desk Cloud`_
* Confluence
    - `Confluence Server`_
    - `Confluence Cloud`_
* Crowd
    - `Crowd Server`_
* Advanced Roadmaps (formerly Portfolio for Jira)
    - `Portfolio for Jira`_ - Advanced Roadmaps
    - `Portfolio for Jira Teams`_ - Advanced Roadmaps
* Insight
    - `Insight Server`_ - Insight for Jira on-premises installation
    - `Insight Cloud`_ - Insight for Jira in Atlassian Cloud
*  Bitbucket:
    - https://developer.atlassian.com/server/bitbucket/reference/rest-api/
    - https://developer.atlassian.com/server/bitbucket/how-tos/command-line-rest/
    - https://developer.atlassian.com/bitbucket/api/2/reference/resource/
* Bamboo:
    - https://developer.atlassian.com/server/bamboo/rest/
* Tempo:
    - https://www.tempo.io/server-api-documentation
    - http://tempo.io/doc/core/api/rest/latest/
* Marketplace:
    - https://developer.atlassian.com/platform/marketplace/rest
* Crowd:
    - https://developer.atlassian.com/server/crowd/crowd-rest-apis/
* Xray:
    - https://docs.getxray.app/display/XRAY/REST+API
* Others:
    - https://developer.atlassian.com/server/jira/platform/oauth/
    - https://confluence.atlassian.com/cloud/api-tokens-938839638.html
    - (OpsGenie) https://docs.opsgenie.com/docs/api-overview
    - (Status Page) https://developer.statuspage.io/

.. _`Jira Server`: https://docs.atlassian.com/software/jira/docs/api/REST/latest
.. _`Jira Cloud`: https://developer.atlassian.com/cloud/jira/platform/rest/v3/
.. _`Jira Software Server`: https://docs.atlassian.com/jira-software/REST/latest/
.. _`Jira Software Cloud`: https://developer.atlassian.com/cloud/jira/software/rest/
.. _`Confluence Server`: https://developer.atlassian.com/server/confluence/confluence-server-rest-api/
.. _`Confluence Cloud`: https://developer.atlassian.com/cloud/confluence/rest/
.. _`Crowd Server`: https://developer.atlassian.com/server/crowd/crowd-rest-apis/
.. _`Jira Service Desk Cloud`: https://developer.atlassian.com/cloud/jira/service-desk/rest/
.. _`Jira Service Desk Server`: https://docs.atlassian.com/jira-servicedesk/REST/server
.. _`Portfolio for Jira Teams`: https://docs.atlassian.com/portfolio-for-jira-server/REST/2.13.0/teams/
.. _`Portfolio for Jira`: https://docs.atlassian.com/portfolio-for-jira-server/REST/2.13.0/jpo/
.. _`Insight Server`: https://insight-javadoc.riada.io/insight-javadoc-8.6/insight-rest/
.. _`Insight Cloud`: https://developer.atlassian.com/cloud/insight/rest/api-group-objectschema/#api-objectschema-list-get

Credits
-------
In addition to all the contributors we would like to thank to these companies:

* Atlassian_ for developing such a powerful ecosystem.
* JetBrains_ for providing us with free licenses of PyCharm_
* GitHub_ for hosting our repository and continuous integration
* Insomnia_ for providing the human rest client easy to test the methods
.. _Atlassian: https://www.atlassian.com/
.. _JetBrains: http://www.jetbrains.com
.. _PyCharm: http://www.jetbrains.com/pycharm/
.. _GitHub: https://github.com/
.. _Insomnia: https://insomnia.rest/
