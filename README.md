Crawly is a python tool that crawls a website.
The git repo is based on https://github.com/JustusRijke/py-cli-boilerplate
The program is inspired by https://linkchecker.github.io/linkchecker/man/linkchecker.html but is meant to be much simpler and only do what the following requirements describe.
It starts with the URL given via the command line and reads all links in the HTML. So an example commandline is: `crawly http://localhost`
The results are stored in a SQLlite database.
It then iterates over the links and repeats this until there are no new URL's found.
Every second, it dumps the SQLite database to a .csv file, so we don't lose (much) data when program crashes or user aborts (CTRL-C).
If an URL is outside the given domain, i.e. we give url www.foobar.com and the HTML contains a link to www.xyz.com, Crawly only checks the return code of the URL.
Crawly reads a config file, .crawly (toml format), which specifies what to log based on the URL return code. For example:
- If any URL in unreachable (i.e. 404, internal server error, etc), log the error.
- If any URL is a redirect, log the warning.
Crawly will be used to test if multilingual websites have correct internal links.
For instance: a page with url /nl should never link to a page with /de (it points to a link that should be updated, user should never be send to other language website, there is a language switcher for that)
Crawly should ignore the ?xxxx part of an url (arguments), it should be an option which is enabled by default.
Claude: you can test the tool with URL http://localhost, this is a local wordpress/woocommerce website for you to test with.
The logging is quite verbose (log all url's to logger.info).

Analyse the requirements, ask for clarification where needed.