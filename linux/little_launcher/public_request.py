"""Requests for public files: no cookies, no saved sign-in, and no unexpected redirects."""
from PySide6.QtCore import QUrl
from PySide6.QtNetwork import QNetworkRequest


def public_request(address, redirects=QNetworkRequest.ManualRedirectPolicy) -> QNetworkRequest:
    """Build a request that carries nothing about the user.

    ``address`` is a string or QUrl. Redirects are refused unless a caller passes another policy.
    """
    request = QNetworkRequest(QUrl(address))
    request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, redirects)
    for attribute in (QNetworkRequest.CookieLoadControlAttribute, QNetworkRequest.CookieSaveControlAttribute,
                      QNetworkRequest.AuthenticationReuseAttribute):
        request.setAttribute(attribute, QNetworkRequest.Manual)
    return request
