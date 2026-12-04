# coding=utf-8

from requests import HTTPError

from ..base import BitbucketCloudBase
from ..common.users import User, AppUser


class Refs(BitbucketCloudBase):
    """
    Bitbucket Cloud Refs.

    Generic base object for any type of ref list.
    """

    def __init__(self, url, *args, **kwargs):
        """See BitbucketCloudBase."""
        super(Refs, self).__init__(url, *args, **kwargs)

    def create(
        self,
        name,
        commit,
    ):
        """
        Creates a ref with the given target commit
        :param name: string: name
        :param commit: string: commit hash

        :return: Ref
        """

        data = {"name": name, "target": {"hash": commit}}

        return self._get_object(self.post(None, data))

    def each(self, q=None, sort=None, pagelen=None):
        """
        Returns the list of refs in this repository.

        :param q: string: Query string to narrow down the response.
                          See https://developer.atlassian.com/bitbucket/api/2/reference/meta/filtering for details.
        :param sort: string: Name of a response property to sort results.
                             See https://developer.atlassian.com/bitbucket/api/2/reference/meta/filtering for details.
        :param pagelen: int: Name of a response property to change page size.
                             See https://developer.atlassian.com/cloud/bitbucket/rest/intro/#pagination for details.

        :return: A generator for the Ref objects
        """
        params = {}
        if sort is not None:
            params["sort"] = sort
        if q is not None:
            params["q"] = q
        if pagelen is not None:
            params["pagelen"] = pagelen
        for ref in self._get_paged(None, trailing=True, params=params):
            yield self._get_object(ref)

        return

    def get(self, name):
        """
        Returns the Ref with the requested name in the repository.

        :param name: string: The requested name

        :return: The requested Ref object
        """
        return self._get_object(super(Refs, self).get(name))

    def exists(self, name):
        """
        Check if the ref with the requested name exists in the repository.

        :param name: string: The requested name

        :return: True if the ref exists

        API docs:
        https://developer.atlassian.com/bitbucket/api/2/reference/resource/repositories/%7Bworkspace%7D/%7Brepo_slug%7D/refs/%7Bname%7D#get
        """
        try:
            self.get(name)
            return True
        except HTTPError as e:
            if e.response.status_code == 404:
                return False
            raise


class Branches(Refs):
    """
    BitBucket Cloud branches endpoint.

    See https://developer.atlassian.com/cloud/bitbucket/rest/api-group-refs/#api-repositories-workspace-repo-slug-refs-branches-get
    """

    def _get_object(self, data):
        return Branch(data, **self._new_session_args)


class Tags(Refs):
    """
    BitBucket Cloud tags endpoint.

    See https://developer.atlassian.com/cloud/bitbucket/rest/api-group-refs/#api-repositories-workspace-repo-slug-refs-tags-get
    """

    def _get_object(self, data):
        return Tag(data, **self._new_session_args)


class RepositoryRefs(Refs):
    """
    BitBucket Cloud refs endpoint: the branches and tags of a repository in one list.

    Branches are returned as Branch objects and tags as Tag objects. Use ``branches``
    or ``tags`` of the repository to get, check or create a single ref.

    See https://developer.atlassian.com/cloud/bitbucket/rest/api-group-refs/#api-repositories-workspace-repo-slug-refs-get
    """

    def _get_object(self, data):
        if data.get("type") == "tag":
            return Tag(data, **self._new_session_args)
        return Branch(data, **self._new_session_args)

    def create(self, name, commit):
        """Not available on the refs endpoint; use ``repository.branches.create`` or ``repository.tags.create``."""
        raise NotImplementedError("Create refs with repository.branches.create() or repository.tags.create()")

    def get(self, name):
        """Not available on the refs endpoint; use ``repository.branches.get`` or ``repository.tags.get``."""
        raise NotImplementedError("Get a ref with repository.branches.get() or repository.tags.get()")

    def exists(self, name):
        """Not available on the refs endpoint; use ``repository.branches.exists`` or ``repository.tags.exists``."""
        raise NotImplementedError("Check a ref with repository.branches.exists() or repository.tags.exists()")


class Ref(BitbucketCloudBase):
    """
    Base object for individual refs.
    """

    @property
    def name(self):
        """Ref name."""
        return self.get_data("name")

    @property
    def hash(self):
        """Commit hash."""
        return self.get_data("target")["hash"]

    def _get_user(self, author):
        """User object of a commit author or tagger, None if it isn't linked to a Bitbucket account."""
        user = (author or {}).get("user")
        if user is None:
            return None
        if user["type"] == "app_user":
            # If the author is an app user, return an AppUser instance
            return AppUser(None, user, **self._new_session_args)
        return User(None, user)


class Branch(Ref):
    """
    Bitbucket Cloud branch endpoint.

    See https://developer.atlassian.com/cloud/bitbucket/rest/api-group-refs/#api-repositories-workspace-repo-slug-refs-branches-name-get
    """

    def __init__(self, data, *args, **kwargs):
        """See BitbucketCloudBase."""
        super(Branch, self).__init__(None, *args, data=data, expected_type="branch", **kwargs)

    @property
    def author(self):
        """User object of the author of the latest commit, None if the author isn't linked to a Bitbucket account."""
        return self._get_user(self.get_data("target").get("author"))


class Tag(Ref):
    """
    Bitbucket Cloud tags endpoint.

    See https://developer.atlassian.com/cloud/bitbucket/rest/api-group-refs/#api-repositories-workspace-repo-slug-refs-tags-name-get
    """

    def __init__(self, data, *args, **kwargs):
        """See BitbucketCloudBase."""
        super(Tag, self).__init__(None, *args, data=data, expected_type="tag", **kwargs)

    @property
    def author(self):
        """User object of the tagger, None if the tagger isn't linked to a Bitbucket account."""
        return self._get_user(self.get_data("tagger"))
