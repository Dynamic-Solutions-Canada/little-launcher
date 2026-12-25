'use strict';

/** Restrict remote navigation and bookmark rendering to ordinary web addresses. */
function validUrl(value) {
  try {
    return ['https:', 'http:'].includes(new URL(value).protocol);
  } catch {
    return false;
  }
}

module.exports = {validUrl};

/** Whether a page belongs to the launcher's address: same host with or without www, never less secure. */
function sameSite(home, page) {
  if (!validUrl(home) || !validUrl(page)) return false;
  const first = new URL(home), second = new URL(page), host = url => url.hostname.replace(/^www\./, '');
  if (host(first) !== host(second) || (first.protocol === 'https:' && second.protocol !== 'https:')) return false;
  return (first.port === second.port && first.protocol === second.protocol) || (!first.port && first.protocol === 'http:');
}
module.exports.sameSite = sameSite;

/** Remote top-level pages stay HTTP(S); native WAR checks govern known extension iframe redirects. */
function allowedPageRedirect(value,isMainFrame,extensionForId) {
  if(validUrl(value))return true;
  if(isMainFrame!==false)return false;
  try {
    const url=new URL(value);
    return url.protocol==='chrome-extension:'&&!url.username&&!url.password&&/^[a-p]{32}$/.test(url.hostname)&&!!extensionForId(url.hostname);
  } catch {return false;}
}
module.exports.allowedPageRedirect=allowedPageRedirect;
