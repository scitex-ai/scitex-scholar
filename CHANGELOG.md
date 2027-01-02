# Changelog

All notable changes to `scitex-scholar` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.39.2] - 2027-01-02

- Read saved papers by library ID from Python using `ScholarLibrary.load_paper()`.
- PDF reading tools return the full extracted content for the selected mode.
  If you set a page limit, the result says how many pages it returned and how
  to get the rest.

## [1.39.1] - 2027-01-02

- Draw citation maps after a standard `pip install scitex-scholar`.

## [1.39.0] - 2027-01-02

- Download the Gaia sample from OpenAlex, then search its papers and draw
  their citation links offline.
- Draw a citation map from OpenAlex using the DOIs of papers you already know.
- No default contact address any more. Set `SCHOLAR_EMAIL` or pass your own
  address if you want to provide one. Unpaywall lookups require an address.
- Sign-in email uses the sender you set in `SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS`.
  Without a sender, Scholar explains what to set and skips the email.
- Require scitex-io 0.16.4 or newer to avoid losing earlier data when saving.

## [1.38.1] - 2027-01-01

- Third-party material removed.
- General PDF search remains available on bioRxiv, medRxiv, and ScienceDirect.
  It uses links that match the current article's DOI or PII, or constructs the
  publisher's PDF URL from that identifier when the article has no matching link.
  The dedicated translators for these sites were removed. arXiv retains its
  translator.
- Removed translator modules for BAnQ and its Pistard catalogue, Bezneng Gajit,
  BIBSYS, Blogger, BOFiP-Impôts, Canada.com, Canadiana.ca, CCfr, the Champlain
  Society collection, Common-Place, Cornell LII, and the Defense Technical
  Information Center. Also removed the Bibliontology RDF export module.

## [1.38.0] - 2026-12-31

Save no longer writes a paper twice, keys stay.

### Changed

- Semantic PDF highlighting uses the optional `scitex-scholar[all]` install.
- The key of a paper in `library export --format bibtex` stays when author or year are corrected
  later; the record keeps it in `container.export_key`. A paper that is in the library already keeps
  the key that every earlier export gave it, also where that is the given name ("Smith, John" is
  `John2020_...`), so no manuscript has to change. A paper that is saved from now on gets the family
  name.
- Save and Save of several no longer take a `library_id` from outside that the library does not
  have. The paper gets an id from its DOI or title; the answer names it.

### Removed

- Bundled copies of ZenRows documentation and articles were replaced with links and short summaries.
- `handle_project_operations` in `scitex_scholar.cli.handlers`. No command led to it, and its list
  of a project ended in a `TypeError`. Use `scitex-scholar library list PROJECT`.

### Fixed

- Search results of PMC, DOAJ and PLOS leave the journal empty when the source gives none;
  they said "PMC Open Access", "DOAJ Journal" or "PLOS Journal".
- PMC search results carry the DOI and the PubMed id; the DOI was looked for in a field that
  the service does not send.
- The resolution of DOIs from Python no longer replaces the record of a paper that the library has.
  In all versions so far, `LibraryManager.resolve_and_create_library_structure` (also `..._async`)
  wrote it anew. Lost were its projects, the list of its PDFs, the key of the `.bib` file, the day it
  was added, and keywords and fields of your own in `metadata.json`. The PDF files stayed, and so did
  the notes, tags and importance that are set on the page: they are in a file of their own.
  `resolve_and_update_library` emptied author, year and journal where none was given, in records of
  the form of early versions. No command and no page uses these functions. Now both only fill what is
  empty, like Save. Scholar cannot bring back what was overwritten; only a backup can.
- The folder of a project may be a link, for example to another disk: `library refresh` keeps the
  project in the records of its papers and renews the links in it, which led nowhere after the
  move. Before, it took the project out of the records, and could remove a good link and write a
  dead one. The web page of a local person offers such a project, lists its papers and saves into
  it. In a host these folders are left out, as before.
- The MCP tools for the library's status and for checking PDFs find the papers of a project, which
  lie behind its links, and those of a `MASTER` on another disk. Before, they counted none. The
  details of the status give title and DOI again, and the id of the paper. The papers of a
  project are the same as for `library refresh`; no other folder is searched.
- "Save" in the search and in the citation graph, the import of a `.bib` file and the Zotero import
  on the web page find a paper that the command line or the hub stored under another id, and fill
  its record. Before, Save made a second record; two records of one DOI kept the web page from
  showing the library. The DOI decides, in any spelling. Where one of the two has no DOI, the title
  must be the same, the first author or the year must be known on both sides, and first author,
  year (one year apart is the same), volume and first page must not contradict. Two records of one
  DOI that a library has already are found by `library dedupe`, which sets one of them aside.
  A `library_id` that comes with a paper and is in the library decides, as before, also when DOI
  or title were corrected.
- Two papers of the same title without a DOI, for example two called "Editorial", are two records
  when first author, year, volume or first page differ. Before, Save and the imports of the web page
  put both into one record, and the second paper was lost.
- No record that cannot be read is written over, by any part of Scholar. Before, the resolution of
  the DOIs of a `.bib` file could do so.
- `bibliography.bib` and `info/<project>.bib` of a project, and a file at the place of a link to a
  paper, are only replaced when Scholar made them. Before, a file of your own could be deleted. Now
  it stays, and a line says what was not written. A file that Scholar wrote may have your entries in
  it: it is kept beside the link as `<name>.replaced-<date>.bib`, and a line names it.
  (`merged.bib` and `combined.bib`, to which the links lead, are generated anew by each run: put
  your entries into a `.bib` file of your own.)
- `--bibtex FILE --project NAME` writes the bibliography of the project. Before, it ended in a
  `TypeError` when the papers were saved.
- `dev skills install --force` and `library materialize` keep the old folder or link until the new
  one is there. Before, both were gone when that failed.
- Save refuses a DOI that another record of the library has, and names that record. Before, there
  were two records of one DOI, and the page did not list the library any more. Now it lists both and
  names `library dedupe`.
- The list of resources of the MCP server counts the PDFs of a project. Before, it was always 0.
- The `library` commands and the web page on your own machine take the library in `SCITEX_DIR`
  when that is set, as the rest of Scholar does. Before, they always took `~/.scitex`. If you have
  set it and papers were saved there from the web page, name that library with
  `--library-root ~/.scitex/scholar/library`, or for the web page with
  `SCITEX_SCHOLAR_LIBRARY_ROOT`. If the library in `SCITEX_DIR` has no papers and that one has,
  the commands and the page say so and name both folders. Nothing is moved.
- `library dematerialize`, and `library link-project-tree --force` on a folder, remove the folder
  only when every file of it is in the library with the same content. Before, the only copy of a
  PDF or a note could be deleted. Now such files are listed and nothing is changed; so too when the
  library is not there, lies in the folder, or has only a link into the folder. The folder goes only
  after the link is made.
- An empty `SCITEX_DIR` counts as not set. Before, Scholar ended in an error.
- `ScholarLibrary(Path(...))` works in the library that is named. Before, it read and wrote the
  default library.
- `add_paper` keeps the authors that are given next to the title, not in a section. Before, they
  were lost.
- The MCP tool that reads a PDF finds it by the DOI of the paper. Before, it found none.

## [1.37.1] - 2026-12-26

### Changed

- An entry of a `.bib` file imported on the web page keeps its own citation key, in the exports of
  the web page, for Zotero and from Python. Before, the key was lost. If another paper of the
  library has that key, the new one gets a key by author and year. The key kept also stays when a
  paper of the same author and year comes later. Papers that are in the library already keep the
  key they had, also when they are imported again.

### Fixed

- `library refresh` keeps the projects of papers when `MASTER`, or the folder of a paper in it,
  is a link, for example to another disk. Before, it emptied the list of projects in their
  records, so `library export`, `library open-urls` and `library list PROJECT` found no papers.
  The links in the project folders were not touched: run `library refresh` once more and the
  lists are filled again. A link further up (`~/.scitex` or the library itself) did no harm.
- In such a library the web page shows the projects of a paper again, and removing a paper also
  removes its links from the projects.
- `add_paper` puts a paper in the index at once when the library, or a folder above it, is a
  link. Before, it was missing there until the index was next rebuilt.
- A paper whose folder is a link has one link in each project. Before, each new name of the link
  (when its PDF arrives, for example) was added beside the old one.
- `library refresh --library-root DIR` makes the links of the projects in that library. Before, it
  made them in the default library, `~/.scitex/scholar/library`. After using this option with an
  earlier version, look there for project folders that you did not make.
- Fetching or importing a paper into a project enters the project in the record of the paper, so
  `library list`, `library export` and `library open-urls` find it at once. Before, they did so
  only after the next `library refresh`.
- Importing a paper that is in the library only fills what is empty in its record. Before, an
  import or "Save" on the web page wrote a new record over it: its list of PDFs, abstract,
  citation counts, projects and all that was entered later were lost. Imports from the command
  line, from Python and from Zotero replaced single values, and `add_paper` the whole record.
- If a `.bib` entry has another title, author, year or DOI than the library, the library's stays.
  The web page names the papers, and the command line and Python warn. From Python,
  `save_papers_to_library(papers, force=True)` replaces them.
- An import does not write over a record that cannot be read. The web page names the paper.
- The web page finds a paper by its DOI when the command line stored it. Before, importing it there
  made a second record, and the library could not be listed any more.
- `paper fetch --force` asks for the metadata again and keeps the rest of the record. Before, it
  lost the projects and files.
- Fields in a record that this version does not know stay when the record is saved.
- An import from Zotero does not replace a PDF of the same name in the library.
- A paper whose author field is blank or starts with a comma no longer stops an export with an
  error. Its key is `unknown` and the year.

## [1.37.0] - 2026-12-25

Tagged, not published on PyPI. Its changes reach PyPI with 1.37.1. The tagged version gave papers
with several authors other citation keys; that change was taken back and is not listed here.

### Changed

- The Connected Papers export gives two papers of one author and year two keys, as the other
  exports do.

### Added

- `sign_in_wait_s` (`SCITEX_SCHOLAR_SIGN_IN_WAIT_S`, 300 seconds): how long Scholar waits for you
  to sign in, with `--browser-mode interactive`.

### Fixed

- When a publisher shows a sign-in page, Scholar says so and goes on to the next paper at once.
  Before, it waited minutes for a PDF that could not come. In the "interactive" mode it waits for
  you to sign in, says for how long, and goes on by itself when the PDF or the article is there.
  If you do not sign in, it does not wait again at that host in the same run.
- Importing or downloading a PDF no longer drops the other PDFs from the record of the paper. The
  new one is named first, and `pdfs_engines` says for each how it came.
- `paper fetch` records each file that you give it (`--pdf-main`, supplements, attachments) with its
  role and checksum, as documented. Before, nothing was recorded, no error was shown, and
  `library audit-files` reported every imported file as unknown. Import a file again with `--force`
  to have it recorded; `--force` failed before on a main PDF, which is read-only.
- The MCP tools `scholar_fetch_papers` and those for background jobs say in one sentence which
  command is missing and what to use instead. Before, they answered with a bare error.

## [1.36.0] - 2026-12-25

### Fixed

- Downloading PDFs by DOI works again: `--doi ... --download`, `--dois`, a project and a .bib
  file. The command called functions that do not exist, and every download ended in an error.
  The PDF is now stored with the paper that has this DOI, also one stored by an earlier version,
  and the record keeps all it had. When the first pages of the PDF show neither the DOI nor the
  title, a message asks you to check it, and it never replaces a PDF stored before.
  `Scholar.process_paper(doi=...)` had the same fault.
- A PDF is stored whether the publisher sends it as a file, the browser shows it in its viewer,
  or it stands in a frame of a page. Before, a file to download was taken for an error with
  recent versions of Playwright, and a PDF in the viewer was not stored at all.
- A large PDF on a slow line is no longer cut off after 5 seconds. Scholar waits as long as data
  arrive, and gives up when nothing has come for a minute.
- What is not a PDF, such as a sign-in page, is not stored as one by an automatic download.
- `LibraryCacheManager.save_entry` no longer empties abstract, authors, year or journal of a
  stored paper when they are not given again. It adds what is new and leaves the rest.
- The web page gives a paper the same citation key alone as in the export of the whole library.
  Before, two papers with one key (`smith2020`) were told apart only in the export.
- `ScholarBrowserManager` can be made without a `browser_mode`; it is "interactive" then, as
  documented. Before, it raised an error.

## [1.35.0] - 2026-12-25

### Fixed

- A search by title gives the paper of that title, or nothing. A review with your title inside
  its own, "... after surgery" for "... before surgery", or simply the first hit of the local
  databases was taken for the paper. Now all words must be the same, and the first author and
  the year must not contradict. Accents, hyphens, TeX and HTML markup make no difference, and
  a subtitle may be left out when the author or the year confirms the paper.
- When no database has the paper, no metadata is returned. Before, everything the databases had
  answered with was mixed into one record of several wrong papers. A second paper of the same
  title no longer adds its volume or abstract to the right one either.
- A failed request is no longer remembered as an answer. A paper looked up while a database was
  down stayed without DOI and title for good; now the next run asks again, also for papers and
  cached answers stored by earlier versions.
- After a download that failed, the newest file of the downloads folder was stored as the PDF of
  the paper, even another paper or a sign-in page. Now it must be a PDF whose first pages show
  the DOI or the title of the paper. A file that is not taken is named in the message;
  `--pdf-main` imports it. This needs pypdf (`pip install 'scitex-scholar[all]'`).
- `verify-cites` no longer says "verified" for the DOI of a sister paper ("Part I" for
  "Part II", "men" for "women"), of another first author or of another year. Such an entry is
  "unverified", and the command shows the words, names or years that differ.
- An export to Zotero takes nothing away from an item that is already there: tags, collections,
  notes in "Extra" and fields scholar does not know stay as they are. The item is found by
  comparing the DOI, or title, author and year, no longer by the first search hit. "John Smith"
  arrives as first and last name. Updates of existing items were refused by pyzotero because the
  key of the item was missing.
- Correct references are not called "unverified" because a database leaves out the subtitle, puts
  the number of an old volume before the title ("IX. On the problem ..."), or has the year of
  the e-book for a book. A subtitle that the database does not have is named in the message.
- Merging .bib files writes every paper once. Papers with one title but different DOIs, such as
  two editorials, no longer replace each other, and the authors of one paper are no longer
  listed twice in two spellings. When a paper came with two keys, the first one stays, and the
  other is kept in the field `ids`, which biblatex reads. BibTeX does not, so the head of the
  file and a warning name each such key. Two papers under one key get two keys, also named.
  A key that now belongs to another paper is told as such: "Key Smith2020 now means 'Kidney
  stones': for 'Sleep in mice' cite Smith20".
  Before, one key in two files stopped the merge, also when both files have the same paper.
- The head of a merged .bib names Scholar, its version and the date. It named a developer of
  Scholar as the author of your file.
- The export of a project's library writes the papers. It said "No papers found" every time.
- A year such as "in press" no longer makes a whole .bib file disappear from the merged file. A
  file that cannot be read is named at the head of the merged file.
- Saving a paper that is already in the library adds to its record. Before, abstract, volume,
  citations and the path of the PDF were erased when the new source did not have them, and the
  paper left the project it was in. A record that cannot be read is not written over, by no
  command; `library refresh` names such files and does the others.
  A save that is interrupted leaves the earlier record, not half of the new one.
- Two papers of the same surname, year and journal are both in the project. The second one was
  stored but not linked, so it was missing from the project and its bibliography.
- A paper read from a .bib file is saved with volume, issue, pages, PMID, arXiv number, keywords
  and web address, and with the entry itself: the library exports it under your own key, with
  all its fields. The web address of an entry is taken for a PDF only when it looks like one.
- An import from Zotero or Mendeley brings all papers, not the first 100 or 20, and says how many
  a limit left out. Highlights in Zotero PDFs are read, tags find their papers, and files of
  group libraries get the right address. A misspelt Mendeley folder gives an error and no longer
  imports the whole library.
- Scholar ends only browsers it started itself. Opening a browser profile that was in use closed
  the browser of the user or of another run; now a message names the process that has it open. The
  lock of a running Chrome is not removed, also when it opened the profile through a link.
  Starting the virtual display no longer ends other programs either. The unused function
  `cleanup_scholar_processes`, which closed every Chrome and every virtual display of the user,
  is gone.
- Enrichment fills gaps and replaces nothing. The title and the abstract in your entry were
  exchanged for those of the record found, when its title was longer.
- An entry without a title is kept, with a warning. It was dropped without a word.
- A project takes several .bib files of one name, such as two `references.bib`. Only the first
  one was used. A file of yours called `combined.bib` is no longer written over, and a file that
  does not exist is named.
- The RIS and EndNote export keeps "Smith, John" as one author. It gave the two authors "Smith"
  and "John".
- Two papers of one author and year get two keys in an exported .bib, each with a word of its
  title: `smith2020sleep`, `smith2020rest`. Both were `smith2020`, and BibTeX cites the first for
  both. The keys change only where papers shared one, and do not depend on the order. One paper
  that is there twice, with and without its DOI, keeps its key.
- `clean_bibtex_for_arxiv` removes a field whole, also when braces stand in its text. The rest
  of such an abstract stayed behind and broke the entry.
- An abstract from PubMed is whole. Only its first part was kept, so "RESULTS: It raised
  mortality." could be missing. Study groups are among the authors, also from CrossRef, and
  PubMed's page numbers are read.
- One DOI is one paper in the library, in capitals or in small letters. Papers stored by earlier
  versions keep their id and are found, in whatever spelling the DOI was stored. `dedupe` also
  recognises a pair of which one has the DOI as a web address.
- A download of the browser is stored as the PDF only when it is a PDF. An archive or a sign-in
  page was stored as `paper.pdf`, and could replace the right one.
- The package for Zotero holds the PDF of every paper, also of two papers of one author, year and
  journal, and every supplement. The title of the paper is in the file name.
- Papers in the trash of Zotero are not imported from its local database.
- `dedupe` keeps what it has set aside before. A second run removed the first copy, with the
  notes in it. The links of your projects lead to the kept paper afterwards, also those that an
  earlier run left dead; the paper was missing from the project and its bibliography. PDFs and
  notes that only the paper set aside has are named with their place, and nothing is joined.
  Of two equal records the newer one is kept; it was a matter of chance.
- `papers.filter(condition, year_min=2010)` applies both. It ignored the year.

## [1.34.2] - 2026-12-25

### Changed
- The tests of a release run on GitHub's machines, with the same driver and private PostgreSQL
  as before. The package is still built on our own machines, and only after every test passed.
- An open-access PDF is fetched with `scitex_web.public_fetch` (scitex-web 0.3.1): public
  addresses only, as before, and now without the proxy and the `.netrc` of the machine.

## [1.34.1] - 2026-12-25

### Fixed

- `SCITEX_SCHOLAR_ALERT_BACKENDS` works: the backends named there tell that a sign-in needs
  a code, has succeeded or has failed. The functions they called had left the `scitex`
  package, and the error was swallowed. `email` uses scholar's own mail settings, all other
  names are backends of scitex-notification (`pip install 'scitex-scholar[all]'`). A notice
  that cannot be sent gives one warning with the way to repair it; the sign-in goes on.
- The MCP tools for the local CrossRef and OpenAlex databases find them. They looked in the
  wrong place and said that crossref-local or openalex-local was not installed.
- Seven examples import `ScholarEngine` and `ScholarPDFDownloader` from where they are.
- The DOI printed on a PDF you import (`--pdf-main`) is compared with the metadata after
  `pip install 'scitex-scholar[all]'`: pypdf, which reads it, was declared nowhere. Without
  pypdf one warning says that the comparison is left out.

### Changed

- Without `SCITEX_SCHOLAR_ALERT_BACKENDS` no notice is sent, instead of `audio,email` as the
  documentation said. The mail with the screenshot of the page that needs a code still goes
  to whoever has set an address and a mail server. With backends named, it goes only when
  `email` is among them.
- A Melbourne sign-in that needs a code sends one notice per backend instead of two.
- There is no built-in default for the mail server: whoever wants mails names it in
  `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER`, and a missing setting is named in the warning.
- The mail with the screenshot is sent only over a connection whose certificate is verified,
  like all other notification mails. For a mail server with a private authority, set
  `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE` to the certificate file of that authority.

### Added

- A test that every module and name imported in the source exists, also those inside `try`.

## [1.34.0] - 2026-12-25

### Added

- `scitex-scholar search --year-min 2018 --year-max 2024`.
- `scitex-scholar search hippocampus -a Smith -t theta -j Nature`: author, title and journal
  are options, each may be repeated, and `-a -Smith` excludes.
  `search "" -a Smith` searches for the author alone.
- A search says how many papers a year bound left out because their year is unknown: below
  the list on the command line, in the statistics line of the page, and as
  `metadata["left_out"]` in Python, REST and MCP.
- A search says how far the local databases reach, as `metadata["literature_reach"]` and
  below the list on the command line, when the installed database reports it. CrossRef and
  OpenAlex in their present versions do not; the values are then empty.

- When several records carry the searched title, the search says how many: beside the paper,
  as `same_title_records`, and in `metadata["title_lookup"]`.

### Changed

- A query that reads like a title is also looked up as one, in the local databases, CrossRef,
  OpenAlex and arXiv at the same time. A query of three words or more goes to the public ones
  when a local database has a paper of exactly that title. All other keyword searches stay
  local as long as the local databases answer. Selected sources remain the only ones asked,
  and no public one is asked where the configuration declares none.
- Of several records with the same title, those of the same authors are one work. The most
  cited work comes first; without citations, the earliest. Of a work, the record of its
  first years leads: one registered again more than three years later comes further down.
- The first paper is called exact only when two sources have it, no earlier paper has the
  same title and every source asked for the title answered. Otherwise a note says so, on the
  command line, on the page and in `metadata["title_lookup"]["note"]`: "Found in one source
  (CrossRef). Check authors and year."
- Papers with the same title but other authors or another year are all shown. Only the
  first was.
- Once the paper of the searched title is found, slower sources get one more second.
  `metadata["not_waited_for"]` names those that did not answer in time.
- arXiv is asked at most once in three seconds, no longer after a refusal, and without a mail
  address.

### Fixed

- The paper of exactly the searched title comes first; case, accents, punctuation and a
  subtitle make no difference. The local databases do not sort by relevance, so it was
  shown far behind or not at all.
- `-a Smith`, `-t theta` and `-j Nature` inside a query are read as options in every search.
  They were searched as words. `-seizure` leaves its papers out; it had no effect.
- "What is a gene?", "Alzheimer's disease" and "Dropout: a simple way" find papers. The
  local databases refused such punctuation, and the search showed nothing.
- "long-duration" and "phase-amplitude" are searched whole. Their second half was taken for
  a word to exclude.
- PubMed papers have their year, also those of an issue over two months. The field was
  empty, and with a year bound they were all missing. Titles with italics are read whole,
  and the DOI of a cited paper is no longer shown as that of the paper.
- Preprints from CrossRef have their year.
- Papers from before 1900 are found. One of them among the hits cost the whole answer of its
  source, or the page. A year that cannot be, such as 9999, now counts as unknown.
- The program ends when the search does. It waited for sources that had been given up.
- A local database that fails is named in the log.
- Two jobs that add the example papers to one library at the same time no longer fail on a
  busy disk: the second one waits up to two minutes for the first, not ten seconds.
- A search keeps to its years. `year_min`, `year_start` or `year:>2018` in the query was
  passed to the sources but not applied to what they sent, so a search from 2018 on could
  return papers of 2012. The bound now holds for the result under each of its names, from
  Python, the command line, MCP and REST, in parallel and single mode. When the local
  databases have nothing in range, the online sources are asked. `-ymin 2018` and
  `-ymax 2024` in a query are bounds too; they were read as words to exclude.
- Papers whose year is unknown are left out as soon as a year bound is given, in every
  search. Some searches kept them.
- A year bound that is no year is an error. It was ignored.
- `Papers.from_bibtex` works with bibtexparser 2; it ended in an error. It also keeps the type
  and key of each entry, and braces inside a title (`The {DNA}`).
- `verify_cites` and `parse_bibtex` read every type of entry with bibtexparser 2. They
  silently left out all but articles, books and conference papers.
- No mail server is built in. The mail with a login screenshot is sent only when
  `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER`, `_ADDRESS` and `_PASSWORD` are set; otherwise one
  sentence in the log names what is missing.

## [1.33.1] - 2026-12-24

### Fixed

- The settings `SCITEX_SCHOLAR_CROSSREF_API_URL` and `SCITEX_SCHOLAR_OPENALEX_API_URL`
  take effect when metadata are looked up. The built-in address of the local databases
  won before, whatever was set.
- A release no longer waits for the answer of a public literature service: the test of the
  enrichment asks a service on its own machine. 1.33.0 was never published for this reason;
  1.33.1 holds everything listed there.

## [1.33.0] - 2026-12-24

### Fixed

- **Enrichment looks a paper up by its DOI when the DOI is known.**
  Releases up to 1.32.0 are affected: `enrich_bibtex` and the enrichment methods of
  `Scholar` could write metadata of a different paper into an entry. The sources were asked
  by title even when the DOI was known; they are now asked for that DOI, and an OpenAlex
  record with another DOI is refused.
- Between two sources the preferred one decides about journal, volume, issue and pages.
  The longer text won before, so "Machine-mediated learning" replaced
  "Machine Learning".
- Journal, ISSN, publisher and open-access PDF of an OpenAlex record are read. They were
  always empty.
- A single-paper lookup keeps year, authors, journal, volume, issue, publisher and pages
  that the entry already has, unless `force` is given.
- Pages come from CrossRef and OpenAlex, and an exported BibTeX entry has `number`,
  `publisher` and `pages`.
- `Papers.filter(...)`, `Papers.sort_by("year")` and `Papers.summary()` work. They ended
  in an `ImportError`. A paper whose value is unknown never meets a bound and is sorted
  last; an unknown field is an error, and so is a misspelt criterion.
- Titles from databases print as they read. `ZrO<sub>2</sub>bioceramics` appeared in reference
  lists as "zro<sub>2</sub>bioceramics": markup becomes TeX, the lost space is put back and
  words such as ZrO, DNA or mRNA keep their capitals. A title from your own `.bib` file is
  not changed by the last rule.
- A paper saved from the search keeps its volume, issue, pages and publisher.
- `verify_cites` accepts a title without its subtitle when the registered title has the
  form "title: subtitle".
- The documentation shows calls that exist. It named `Scholar.search()`, `single` and
  `bibtex --bibtex`, which do not.

## [1.32.0] - 2026-12-24

### Changed

- Needs scitex-sdk 0.5.34 (`scitex_sdk.files_below`) for the GUI in a host.

### Fixed

- **In a host, a user's library is read and written inside that library**:
  papers, annotations, PDFs, saved searches, saved graphs, source preferences
  and the project folders. Scholar's own links (`<project>/<name>` to
  `MASTER/<id>`) work as before. On a person's own machine a library kept on
  another disk through a link works as before.
- An open-access PDF is fetched from public http(s) addresses only, at each
  redirect too, up to 200 MB.
- Text in the citation graph's lists is also escaped for quoted attributes.
- A project folder holding a link to `MASTER` itself no longer stops the
  library list.
- `scitex-scholar mcp start` starts again. It ended at once with
  "asyncio.run() cannot be called from a running event loop". It now serves
  the tools that `mcp list-tools` prints.
- `verify_cites` no longer reports a correct reference as a weak title match
  when CrossRef registers its subtitle in a separate field: the bib title is
  compared with the registered title and with title plus subtitle.

## [1.31.1] - 2026-12-16

### Fixed

- `papers_list` (`GET /api/v1/scholar/papers`) answers inside its deadline
  when one source is slow or throttled: each source gets at most 60 % of the
  deadline (its results alone are dropped), and the answer is handed over
  as soon as the search returns instead of after the event loop has waited
  for the timed-out source's thread. (1.31.0 was tagged but not published.)

## [1.31.0] - 2026-12-15

### Added

- The `/api/v1/scholar` REST API and MCP tools, declared once as a
  scitex-sdk `scitex.apis` plugin (`scitex_scholar._rest:PLUGIN`), so any
  SciTeX host serves them with its keys, scopes, metering and idempotency:
  - `scholar.papers.list` — `GET /api/v1/scholar/papers?q=...` (scope
    `scholar:papers:read`, MCP `scholar_papers_list`): one cursor page of
    the `ScholarSearchEngine` search in the v1 `data` envelope, with
    `sources`, `year_min`, `year_max`. Declared `public_eligible`, so a
    host may open it to anonymous callers. It is the successor the legacy
    hub endpoint `/api/v1/scholar/search/` names.
  - `scholar.bibtex-entries.enrich` — `POST
    /api/v1/scholar/bibtex-entries/enrich` with `{"bibtex": "..."}` (scope
    `scholar:bibtex-entries:write`, MCP `scholar_bibtex_entries_enrich`):
    the `bibtex enrich` metadata lookup on BibTeX text, answering the
    enriched text with cite keys kept. Bounded to 200 KB, 50 entries and a
    30 s deadline (entries not finished come back unchanged and are
    counted). The input is never read as a path, and nothing is written to
    the library.
  - The Python API behind them: `scitex_scholar.papers_list(...)` and
    `scitex_scholar.bibtex_entries_enrich(...)`.

### Fixed

- `Scholar.load_bibtex` (and every other library operation) no longer fails
  with "'module' object is not callable" after the `storage.ScholarLibrary`
  submodule is re-imported: the service mixin binds the class from its
  defining module.

## [1.30.0] - 2026-12-15

### Added

- `verify_cites(..., title_similarity=fn)` (and `classify(..., similarity=fn)`):
  a caller that shares a title normaliser with other checks injects it, so
  every check reads the same title the same way. scitex-writer passes
  scitex-clew's `title_similarity`, the normaliser clew's citation check
  uses; scholar stays clew-agnostic (no import of scitex-clew). The default
  scorer is unchanged.

### Fixed

- The 390px header test accepts scitex-sdk 0.5.22's one-row phone header
  (`nowrap` plus a capped title) as well as the older wrap rule; it pinned
  only the wrap rule and failed every PR against the current SDK.

## [1.29.8] - 2026-12-06

### Added

- `scitex-scholar bibtex enrich --bibtex BIB [--project P] [--output OUT]`:
  metadata-only enrichment of a BibTeX file's papers into the library (and
  the project collection `P`). No browser, no PDF download, and the input
  file is never rewritten, so editors (scitex-writer's Enrich button) can
  run it on a server without breaking the manuscript's cite keys. The
  Writer <-> Scholar project-collection contract is documented in the
  library-management skill.

## [1.29.7] - 2026-12-03

### Fixed

- One BibTeX field encoder for the whole package
  (`_bibtex_text.encode_bibtex_field`), used by every writer: project
  `combined.bib` / `bibtex import` output, `library export`, `to_bibtex`,
  the metadata-to-BibTeX converters, the local-DB export and the
  Zotero/integration citation formatters. Values are treated as BibTeX
  source: only a bare `&`, `%` or `#` and an unpaired brace are escaped;
  accents (`{\'e}`), `\&`, `--` ranges, `~`, inline math and case-protecting
  braces are written as read, and `url`/`doi`/`eprint`/`file`/`pdf` are
  verbatim. `library export` and `metadata2bibtex` no longer double
  backslashes (which turned `{\'e}` into a TeX line break and `\&` into
  `\\&`); `to_bibtex` no longer escapes `$`, `_`, `~`, `^` or `\`.
- A paper read from BibTeX keeps every field it was read with, byte for
  byte; enrichment only adds the fields the entry did not have (it used to
  overwrite `author`, `journal` and `url` with the engine's plain text).
  load -> enrich -> merge -> write is covered by a round-trip test on arXiv-,
  Crossref- and journal-shaped entries. Requires scitex-io >= 0.7.2.
- `library export --format bibtex` no longer crashes when stored authors are
  name dicts (`{"family", "given"}`); they are written as `Family, Given`.

### Changed

- `_cli/library.py` (1965 lines) is split into focused `_cli/_library_*.py`
  modules with no behaviour change (#323); `scitex_scholar._cli.library`
  still re-exports every name.

## [1.29.6] - 2026-12-03

### Fixed

- BibTeX output (project `combined.bib`, `bibtex import` output, exports)
  escaped every brace in every field, so a protected title word such as
  `{XScientist}` or `{DNA}` came out as `\{XScientist\}` and printed literal
  braces in LaTeX. Field values are BibTeX source: balanced braces and
  existing escapes are now written as read, and only a brace with no partner
  is escaped (`escape_unbalanced_braces`). Re-merging a merged file is
  stable. Requires scitex-io >= 0.7.1, whose loader keeps literal `\{...\}`
  escaped and no longer drops values nested two or more levels deep.
- `bibtex import` no longer aborts, or starts an institutional SSO login,
  when a provider is configured but its session is missing or expired. The
  import reads the cached session state only (`ScholarAuthManager.
  session_state_async`), warns once, skips the SSO-dependent steps (browser,
  PDF URL discovery, PDF download) and finishes with metadata enrichment.
  Entries that cannot be enriched are kept as read instead of being dropped,
  enriched entries keep their citation key, entry type and brace-protected
  title, and only the processed file is linked into the project bibliography
  (linking the input as well put every key in it twice).
- `ScholarAuthManager()` read the provider email variables once, at import
  time; it now reads them when the manager is created.
- The University of Melbourne SSO automator no longer logs the login name
  and no longer captures a debug screenshot/HTML of the page right after the
  password is filled in. Its MFA steps moved to `auth/sso/_unimelb_mfa.py`.
- Test infrastructure: subprocess coverage is now configured declaratively via coverage.py's `patch = ["subprocess"]`; `tests/conftest.py` no longer writes a `.pth` hook into site-packages or overwrites caller-owned `COVERAGE_PROCESS_START` / `COVERAGE_FILE`.

## [1.29.5] - 2026-11-26

### Fixed

- Library tab: selecting a project whose library folder does not exist yet (a
  project created on the Hub before its first save, #312) listed the whole
  library, i.e. other projects' papers. A selected project now lists only the
  papers filed under it, so a new project starts empty and shows its first
  save. (First save already creates the folder for SDK-authorized projects
  since 1.29.4.) Project filing helpers moved from `_django/views.py` to
  `_django/project_filing.py`; `views` re-exports them.
- `verify_cites`: a metadata lookup that could not be made (HTTP 429 rate
  limiting, 5xx, no response) is reported as the new status `lookup_failed`,
  with the service and HTTP status in its provenance. Before, a throttled DOI
  lookup came out as `unverified` "hit but weak title match (sim=0.0)", and a
  throttled title-only lookup as `hallucinated`. A genuine miss (404, empty
  result) is unchanged. `lookup_failed` fails an `unverified` (or
  `lookup_failed`) gate with exit code 15. `default_resolver` raises
  `LookupFailed` and takes an optional `engines=` mapping (#314).
- `verify_cites`: macro parameter placeholders such as `\cite{#1}` in a
  `\newcommand` body are no longer counted as cite keys, and `.tex` under
  `legacy/` and `archive/` is no longer scanned (scitex-ai/scitex-writer#527,
  scitex-ai/scitex-writer#528).

## [1.29.4] - 2026-11-20

- Read a selected library paper’s saved PDF in the Live Paper component when mounted. Standalone Scholar offers a browser link to the same scoped PDF.

## [1.29.3] - 2026-11-20

### Fixed

- Saving references into a newly selected project no longer requires an
  already-created library directory. Single and bulk saves provision a
  missing filing directory only when the request's SDK project provider offers
  that project. Unknown, reserved and symlinked targets remain refused, and
  provider failures propagate before any paper is written.

## [1.29.2] - 2026-11-08

- Include the canonical Scholar CLI vocabulary in wheels and source distributions,
  so installed audit dispatchers recognize Scholar terminology when its CLI is
  mounted by the SciTeX umbrella.

- Use the SDK-owned app and UI capabilities after retiring the separate
  app/UI distributions, with regression checks for shared header assets. Run the
  port-ownership controls against the SDK provider rather than skipping them
  because the retired app package is absent.

## [1.29.1] - 2026-11-03

- Declare pytest-xdist for the full native test runner instead of inheriting an
  undeclared copy from the base image. Keep complete dependency resolution,
  coverage, required private PostgreSQL and source-bound release artifacts.

- Use the published SDK official favicon instead of a removed leaf asset, so
  strict production static-file manifests render the Scholar page successfully.

- Add an accessible selected-paper Library reader in the shared SDK Details
  pane with full stored metadata/abstract, truthful missing states and explicit
  citation copying. Preserve selection through sorting and clear filtered-out
  papers. Keep annotations/actions explicit and honor their hidden state.

- Keep the shared SDK Details pane while grouping Sources, Sorters and Filters
  like the reference UI. Add stable citation/impact-factor sorting of loaded
  results, preserve work selection and provider relevance order, and reset
  paired search bounds without triggering another search.
- Escape plain bibliographic text for BibTeX/LaTeX exactly once, preserving identifiers, URLs and non-TeX exports. Limit abstracts before encoding so escape commands remain complete; actual MNIST bibliography now typesets its journal ampersand.

- Add an explicit, dry-run-first MNIST showcase Library adapter with four primary-source-verified references, no-overwrite Paper/PaperIO admission and additive project links. Preserve existing user metadata, links and bibliographies; no automatic GET seeding, network, model run or derived-store write.

- Require SDK 0.3.17 for the declared user/project scope capability contract in
  GUI and development installs. The shared SDK owns version-badge appearance;
  remove the leaf typography/color override.

- Opt into the shared SDK main-details desktop layout: 320px Details default,
  responsive phone panes, and preserved host-restored inline widths through
  collapse/expansion. Remove Scholar's competing 208px/flex column geometry.
- Use the SDK app_static content-hash helper for active CSS/JavaScript URLs,
  including the graph client. The required shared layout and scope contracts
  are available in the published SDK 0.3.17.

- Add Library work selection and Graph selected, preserving selection while
  sorting. Both Search and Library accept 1–20 distinct valid DOI seeds and
  refuse larger selections explicitly instead of silently truncating them.
- Keep Graph focused on its visualization, with compact links to select works
  in Search or Library and the saved Graph Library below the visualization.

- Add explicit local Crossref search pages with provider totals, continuation
  offsets, and Load more. Page requests remain bounded while total access is
  no longer capped at 1000. Counts identify source matches before filters and
  deduplication; online/multi-source search retains its bounded list contract.

- Remove redundant Search/Library card titles and the duplicate search-help
  trigger; keep one functional in-field help control.
- Keep sorting and collapsible source/filter options in the shared Details pane,
  freeing the main toolbar for actions on selected papers. Selection actions
  are disabled until applicable works are selected.
- Label the current result request size honestly and version updated search
  assets for ordinary reloads.

Graph Library keeps its per-user JSON file authoritative even when the optional
shared mirror is stale or read-only. Lock and atomically replace graph recipes,
retain legacy database-only recipes, and use the actual shared-store read API.
Save/load all DOI seeds and graph width for multi-paper networks. Mounted hosts
can provide an authorized user-home capability for durable `.scitex/scholar/library`
persistence; existing explicit root/base overrides remain supported.

- Keep release checks aligned with current behavior: follow content-versioned
  stylesheet imports, test actual collapsible controls and source labels, and
  exercise real local pagination through correctly owned test modules. Document
  bounded multi-source searches and saved graph recipes without snapshot claims.

## [1.29.0] - 2026-11-01

Operator 2026-10-22 checklist ("Results ... To unlimited"): the
results cap rises 500 -> 1000 across the Search tab dropdown, the
`search` API clamp, and the CLI `--max-results` range (default stays
50). Fully unbounded stays out: per-engine fan-out derives from this
bound and throttled external sources (1-3/s) would stall.

## [1.28.1] - 2026-11-01

Patch: project picker adopts the SDK scoped project listing view
(0.3.16, PR #90; legacy byte-compat standalone,
user_scope_disabled_reason=None on ScholarLocalProjectProvider).
Search tab renamed "Search databases" -> "Search" (old-direct
parity, JA catalog recompiled); Search API emits
metadata.sources_unavailable and the tab renders an
"unavailable on this server" notice instead of a bare
"No papers matched" when the default corpus is absent.

## [1.28.0] - 2026-10-26

New CLI verb: scitex-scholar search QUERY (thin adapter over
ScholarSearchEngine.search, the same CUI api/search forwards to).
Options: --max-results (default 50), --mode, --json, --dry-run.
Documented in docs/sphinx/cli.rst.

## [1.27.3] - 2026-10-26

Details-strip polish: wrapped source rows stay legible in the fixed
208px strip (checkbox pinned to first line, rates in a fixed right
lane, tier labels breathing, stacked rows gapped). Scoped to the
strip; main search form untouched.

## [1.27.2] - 2026-10-26

Brief-04 follow-up: compact 44px controls outside the tall query row
(search toolbar selects, Library filter sort select, Details-strip
controls) so rows align old-direct style. Pinned by
test_compact_rows_share_one_44px_control_height.

## [1.27.1] - 2026-10-26

Operator color discipline: no rounded containers — radius removed from
Library rows/cards/toolbars, the stepper bar, the search queue, and
graph seed items (buttons, badges, dots, and textarea keep theirs);
dead .graph-saved-list CSS deleted.

## [1.27.0] - 2026-10-26

Operator brief-05 Graph tab: seed-from-works (Search bulk Graph pill +
Library per-row Graph button, single or multi-seed dispatch) and a Graph
Library card with full CRUD UI (save/list/rename/delete over
api/graphs/*). Supersedes the 2026-10-23 seed-only direction.

## [1.26.0] - 2026-10-25

Operator brief-04 parity: Details columns are the shared scitex-sdk
panes element (layout="app"); results default 20 -> 50 (old-direct
fetches 25-50/source, no UI cap); toolbar controls share compact 44px;
JA catalog extended (Browse, stepper, empty state, tier labels, updated
graph-health wordings) with translate-as extraction fix.

## [1.25.0] - 2026-10-24

Old-direct Search parity (operator 2026-10-24 screenshots): the query is a
multi-line textarea with a syntax-teaching placeholder and in-field
Ctrl+K + `?` help (Enter submits, Ctrl+K focuses); the shared control
height matches old-direct's tall query box; the action toolbar + pipeline
stepper stay visible pre-search; Details defaults to old-direct (only
Crossref (SciTeX) checked). JA catalog regenerated.

## [1.24.0] - 2026-10-24

Graphs as CUI package data: `citation_graph/_saved_graph_store.py` gains
`list_graphs`/`save_graph`/`delete_graph`/`rename_graph` (per-user file
authoritative, `scitex_dev.store` best-effort mirror: put on save, hide on
delete, put on rename). Fixes `api/graphs/*` delete/rename never reaching
the store mirror (rows resurrected, renames lost on provisioned hosts) and
the `Query.eq` drift against scitex-dev 0.62 (store reads now use the
`rows()` door, like `storage/_library_index`). The Django views are thin
adapters with an `_opener` injection seam (no mocks).

## [1.23.0] - 2026-10-24

Old-direct parity slices 2-3 + CUI storage: the Results header gains the
Ready -> Searching -> Done pipeline stepper with timer (ported from hub
`_toolbar-status.ts` onto the leaf fetch lifecycle); the result-count
dropdown offers 200/500 (backend clamp lifted 100 -> 500, 20 stays
default). Sources regroup into Local (fast, unlimited, infinity badges)
+ External APIs (per-source 1/s-50/s rate labels, email/rate notice).
Saved graphs move onto `scitex_dev.store` (declared Schema, file stays
authoritative with backfill/dual-write; store outage serves the file).
New `_hook_rules.py` declares scholar's leaf scope (5 rules) with the
`scitex_dev.hooks` entry point, mirroring scitex-storage.

## [1.22.0] - 2026-10-24

Old-direct parity slice 1 -- flat Search Details: the nested
`Details > Databases > +Advanced` card stack is deleted. Sources (11),
Filters (6), search mode, ignore-cache, and CrossRef status render as flat
rows under one Search section; control ids and JS wiring unchanged. Served
from the hub venv by direct template/static sync for the live check.

## [1.21.0] - 2026-10-23

Seed-only Graph tab: the typed-DOI Build Citation Network card and the
Saved graphs card are deleted (backend `api/graphs/*` endpoints kept for
Library-tab CRUD). Seeds build directly at the fixed graph width; Search
per-result buttons jump to the Graph tab and dispatch one-shot
`scholar:build-graph` events. Tab content full-bleed: the 16px wrapper
padding is removed (cards keep their own inner padding).

## [1.20.0] - 2026-10-23

Operator Scholar UI batch (2026-10-23): header, Details, inputs, favicon,
and the old-direct Details follow-ups.

### Added
- Header project picker with user-scope opt-in: an explicit "No project
  selected" user-space state; the selection is the on-screen scope
  indicator and drives `?project=` filtering/saves.
- Collapsible Details sections (old-direct ctrl-section parity): click or
  Enter/Space on a section header toggles it, chevron rotates,
  `aria-expanded` stays in sync.
- Graph backend status row inside the Graph Details section (same
  `#serviceStatus` id the health probe renders into).

### Changed
- Shared control height is the two-line `--scholar-search-height` (52px):
  inputs, selects, and buttons resolve the same token, so each row's
  controls align exactly (old-direct one-height parity).
- Official-mark favicon via a leaf `favicon_href` override (white snake on
  navy, byte copy of the SDK-develop mark). SUNSET: drop the override once
  the installed SDK serves the official mark.
- Library Details carries no project selector (header picker only);
  per-row filed-project chips stay (display only).
- Export select clamps to the narrow Details strip (`flex: 1 1 8em`,
  `min-width: 0`) instead of overrunning its card.
- Advanced toggle marker is ASCII-safe (`+`/`–`, was tofu-prone U+25B8/25BE).
- The shared Service Status expander is deleted (it duplicated the per-tab
  status rows).

### Fixed
- `?project=owner/slug` (SDK picker id contract) accepted by the library
  project filter; unknown-but-safe selections degrade to unfiltered,
  writes stay fail-closed (verified live with hub slugs).

## [1.19.0] - 2026-10-20

Old-direct unification tail (U1-U8, PR #252-#259) + the four hub-only
search engines (PR #260-#263) + the official navy favicon (PR #251):

### Added
- Search syntax-help endpoint + `?` header affordance (U1, PR #252).
- Search engine queue-status chrome bound to the pipeline progress
  callback (U2, PR #253).
- Source-selection persistence: visitor localStorage + file-user
  user-root JSON, no UserPreference model (U3, PR #254).
- Bulk citations in RIS/EndNote over selected results (U4, PR #255).
- Graph step zoom in/out on the renderer transform (U5, PR #256).
- Graph download-PNG rasterized from the live SVG (U6, PR #257).
- Graph node detail sheet from loaded metadata, Esc + focus return
  (U7, PR #258).
- bioRxiv search engine (PR #260).
- DOAJ search engine (PR #261).
- PLOS search engine (PR #262).
- PMC search engine with esummary metadata (PR #263).
- Official navy favicon (white snake on navy) via the branding
  partial (PR #251).

## [1.18.0] - 2026-10-19

Old-direct unification, 11 slices (PR #237-#247), plus Scholar tabs
convergence onto the SDK content-tabs SSoT primitive (PR #236):

### Added
- Search Sources grid end to end (?sources=) (slice 1, PR #237).
- Search range filters: year, cites, IF (slice 2, PR #238).
- Results-header tools: abstract toggle, open URLs, BibTeX (slice 3,
  PR #239).
- Library annotations: sidecar backend + details UI (slice 4, PR #240).
- BibTeX import preview-before-save (slice 5, PR #241).
- Graph multi-seed + query builds API parity (slice 6, PR #242).
- CSV library export (slice 7, PR #243).
- Single-paper citation endpoint (slice 8, PR #244).
- Saved-graphs UI: save/load/delete (slice 9, PR #245).
- Library remove + graph rename close-out writes (slice 10, PR #246).
- Open-access PDF download (slice 11, PR #247).
- Scholar tabs converged onto the SDK content-tabs SSoT primitive
  (PR #236).

## [1.17.0] - 2026-10-19

### Added
- Retry on Scholar error fallback states (UX standard, PR #232).
- Decluttered Scholar results header (CCT4429, PR #231).

## [1.16.0] - 2026-10-18

### Added
- Search sorter/filter controls with bulk save and save-enrich pills
  (parity slice 2, PR #224).
- Graph seed-from-library picker plus How-It-Works surface (parity
  slice 3a, PR #225).
- Zotero and Connected Papers import reflection (parity slice 3b,
  PR #226).
- Project-sync UI reflection (parity slice 3c, PR #227).

### Fixed
- Vendor the docs bundle through a rolling PR instead of a bot push (#222).
- Single-assert test pins (STX-TQ007, PA-306 audit).

## [1.15.1] - 2026-10-17

### Fixed
- Removed the empty left sidebar on all Scholar workspace tabs (Search
  and Library showed a 240px empty column holding only graph hints);
  graph controls moved into the right status strip (graph-tab-only) and
  the rightmost column is titled Details (PR #219).

## [1.15.0] - 2026-10-17

### Added
- SDK SSoT app header (writer shape): shared `app-header.css` owns the
  40px row, title + live leaf version, subtitle removed (PR #216).
- Saved graphs file endpoints `api/graphs/save|list|delete` (old-direct
  parity slice 1, hub SavedGraph shape; PR #216).

## [1.14.0] - 2026-10-17

### Added
- Service Status sidebar paragraph renders Japanese under a JA locale:
  `graph_health` error/detail/fix go through gettext with JA catalog
  entries (PR #213).
- Swipe navigation between Search/Library/Graph tabs on phone layouts,
  following the SDK Panes swipe contract (PR #213).
- Service Status moved to a right-edge LED strip (old Sources dots+expand
  style), collapsible to a rail (PR #213).
- Standalone boots light by default (stored preference still wins);
  theme-aware graph marks (PR #213).

## [1.13.5] - 2026-10-15

### Fixed
- Live-search abstracts served raw JATS tags (`<jats:p>`); stripped via
  `TextNormalizer.strip_html_tags` in `_strip_markup_from_search_abstracts`,
  with regression test (PR #209).
- Removed `scitex-app`/`scitex-ui` shims: Django views, server, apps,
  settings, and templates now import `scitex_sdk.app.embed` +
  `scitex_sdk.ui`; zero `scitex_app`/`scitex_ui` imports remain
  (AST-verified) (PR #209).
- Hardened leaf responses: per-user search/graph cache scope + cap, bulk
  body caps, no untrusted-input echo or endpoint-address disclosure, JS
  escaping (PR #209).
- Regenerated PS-140 cross-package import gate for `scitex-sdk` (PR #209).
- Release artifact assertion ignores the `uv build` dotfile stub
  (`dist/.gitignore`) instead of failing a correct wheel+sdist pair
  (PR #208).
- Docs-vendor push step no longer masks a rejected push green: removed
  `continue-on-error` so a protected-branch rejection goes RED (PR #209).

## [1.13.4] - 2026-10-10

### Added
- **`storage.master_*` primary file-store verbs for thin web layers**
  (`paper_id_for`, `add_paper`, `get_paper_path`, `list_papers`):
  the `MASTER/<paper_id>/` write path (PDF/BibTeX/package-schema
  `metadata.json`, flat-key fold, legacy `papers/` read fallback) now lives
  in the leaf instead of being reimplemented by hosts. `add_paper` puts the
  single derived index row on the shared store best-effort — a store outage
  warns and never fails the save.
- **`cli._project_tree.link_project_tree` targets any unix user's library**
  via `library_root=` or `SCITEX_DIR`, so mounted web deployments can link
  `<project>/.scitex/scholar/library` without knowing leaf internals.

## [1.13.3] - 2026-10-03

### Fixed
- The leaf index context accepts the generic host's optional project argument
  while preserving request-owned scope and Library roots (PR #198).
- Standalone and embedded Scholar content share the same canonical workspace
  body within the SDK shell (PR #199).
- Scholar tabs initialize on initial load and module injection, with repeated
  events scoped to the current Scholar root (PR #200).

### Added
- A lazy, leaf-owned `content_renderer` renders the canonical workspace body
  and assets using the trusted host mount, preserving standalone behavior.

## [1.13.2] - 2026-10-03

### Fixed
- Release verification child processes retain the declared dependencies
  layered by the CI SIF, while preserving their offline controls and assertions.
- Includes the standalone SDK shell and index-context changes listed below.
  The `1.13.1` tag did not publish because release verification failed.

## [1.13.1] - 2026-10-03

### Fixed
- Single and bulk Library saves preserve flat library rows and nested Paper
  payloads, and reject malformed bulk JSON envelopes (PR #191).
- Scholar declares user scope consistently in its index, header, and manifest
  (PR #192).
- The standalone shell uses the shared SDK language context and canonical
  Django app entry point (PR #193).

### Added
- The existing index context is available through the lazy, leaf-owned
  `context_builder` declaration for host discovery (PR #194).

## [1.12.0] - 2026-09-17

### Fixed
- **The citation-graph health route no longer fails the normal initial load
  with a same-origin 503** (P5 beta E2E blocker). Opening the app emitted
  `503 /api/graph/health` on *every* page load: `CitationGraphManager.checkServiceHealth()`
  ran from `DOMContentLoaded`, so an optional backend that is simply
  unconfigured was reported as a 5xx — and a host that refuses to allowlist 5xx
  cannot front that. The route now answers **200 in five truthful states**
  (`unconfigured`, `configured` — present but *not* probed, `healthy`,
  `degraded`, `unavailable`), the initial load asks for configuration only with
  **no network call**, and the live canary probe runs via `?probe=1` when the
  Citation Graph tab is opened, at most once per page. A configured but
  unreachable backend still reports `unavailable` with its cause and fix: the
  5xx is gone, not the failure. The three graph *build* routes
  (`network`/`related`/`paper`) keep their 503 on purpose — they are
  user-initiated actions, and a failed action is truthfully a 5xx. Measured
  before/after: the same initial load produced 52 same-origin responses
  including one `503`; now 52 responses, 0 5xx and 0 4xx, in both the
  unconfigured and the configured-but-unreachable case.
- **Scholar standalone GUI now follows the light/dark theme** (UI226). The
  scholar-owned surface tokens (`--bg-*`, `--accent-hover`, `--edge-color`)
  were pinned to DARK literals in `:root` with no `[data-theme="dark"]`
  override, while the seven shadowed text/border tokens are theme-aware — so
  in light mode the shell/sidebar/search panel stayed near-black with dark
  text on them (dark-on-dark, low contrast) over a white shell body. The fix
  mirrors scitex-ui `theme.css`'s own pattern: light values in `:root` (the
  shell's own light surfaces) and the original dark literals under
  `[data-theme="dark"]`, so dark mode is unchanged and light mode is coherent.

### Added
- **Metadata enrichment is now a contextual Library operation** (product
  compass #106). The Library tab lists the user's local library and each paper
  row carries an **Enrich** action, instead of enrichment being a top-level tab
  (#105 removed it). Two new API routes back it, both thin adapters over the
  package's own storage + enrichment layer (the same code the `library` CLI
  drives): `GET /api/library` lists the user's MASTER metadata files directly
  (file-scoped, so it is always the calling user's local library and never a
  shared store), and `POST /api/library/enrich` runs
  `ScholarPipelineMetadataSingle.enrich_paper_async` on one paper and writes the
  enriched metadata (abstract, citations, impact factor) back to the same
  per-user record. No account is required — standalone user scope is the local
  `~/.scitex/scholar/library`, per the 2026-09-02 "standalone works without an
  account; the local library is the default" constraint. The tab bar is
  unchanged (Search databases / Library / Citation Graph).

### Changed
- **The GUI/server stack and the MCP server are OPTIONAL again — guarded
  imports, not hard dependencies.** The previous packaging pass resolved the
  PS-233 (runtime-import-dependency-undeclared) findings by DECLARING every
  unguarded import in `[project.dependencies]`, which made a bare
  `pip install scitex-scholar` pull `django` + `scitex-app` + `scitex-ui`
  (and `fastmcp`, `scitex-config`, `scitex-dict`, `numpy`). Those capabilities
  are optional for this package, so the remedy is now a guard at each of the
  31 import sites: `django` / `scitex-app` / `scitex-ui` name
  `pip install 'scitex-scholar[server]'`, `fastmcp` names
  `pip install 'scitex-scholar[mcp]'`, and the rest name their own
  distribution. The declarations were removed from `[project.dependencies]` —
  a guarded import must not be declared.
  The seam matters: `_cli/gui.py` imports `_django/_server.py` at module top
  (for `DEFAULT_PORT`), so `_django/_server.py` now imports WITH OR WITHOUT
  scitex-app and `run()` refuses by name, while the Django-only modules
  (`apps.py`, `settings.py`, `urls.py`, `views.py`, `_standalone_urls.py`)
  fail loudly at import with the extra to install. `scitex_scholar._mcp_server`
  stays importable without fastmcp with `mcp = None` + `MCP_AVAILABLE = False`
  and an ERROR log naming `[mcp]`. Verified: `import scitex_scholar`,
  `--version`, `--help`, every non-GUI subcommand and `mcp doctor` all work
  with the four distributions uninstalled, and the `gui` subcommands exit 1
  with the actionable sentence instead of a traceback.
- **The Scholar database-search input is larger and visually primary** (product
  compass #93). The input height is now driven by a scholar-owned
  `--scholar-search-height` token (48px == scitex-ui's `--spacing-xxl` step,
  larger than the 36px `--input-height` standard) declared in the app's own
  linked CSS. This replaces the earlier `var(--input-height, 44px)`, which on
  the standalone route silently fell back to a hardcoded 44px because the
  standalone shell links `scitex_ui/css/shell/*.css` but not
  `primitives/spacing.css` where `--input-height` is defined — i.e. it was
  exactly the "hardcoded cross-app styling" #93 asked to avoid. The token keeps
  the input larger than the standard control and the existing 44px+ touch
  target, and stays consistent whether the app is served standalone or mounted
  in the hub. On a 390px viewport the larger input made the input + button +
  results row overflow (button clipped at the right edge), so below 768px the
  search form row stacks vertically and the flex input is allowed to shrink.
- **The standalone GUI is search-first, and backend API infrastructure is no
  longer the default researcher view** (compass 2026-09-10, L303/L653/L316/
  L345). The Search tab is now the default (was: Citation Graph); the paper
  search input and the tab bar carry a 44px touch-target minimum, keyed to the
  shared scitex-ui `--input-height` token with a `44px` fallback so the target
  is accessible now and grows with the upstream token when it merges.
  Advanced query syntax, the search source (mode), the "Ignore cache" control
  (wired to the existing `/api/search?no_cache=` / `mode=` params), and the
  CrossRef API status moved out of the always-visible sidebar into a collapsed
  "Advanced" section in the Search tab, so a first-time user sees a keyword box
  instead of a raw endpoint. The Library placeholder tab now shares the same
  container as the content tabs so switching does not shift the layout, and each
  search result with a DOI offers a quiet "Build citation graph" action that
  prefills the Graph tab — a graph can be started from a search result rather
  than only via the top-level tab.
- **The Search surface now says where it searches** (compass 2026-09-10,
  TODO 115/116). The tab and submit button read "Search databases" and the
  description names the external databases (OpenAlex, Crossref, PubMed,
  Semantic Scholar) and states it searches external databases, not the
  Library — so a user is not left guessing that the (not-yet-built) Library
  is the default target.
- **Metadata Enrichment is no longer a top-level tab** (compass 2026-09-10,
  TODO 105). Small operations should not be promoted to top-level navigation;
  the Enrichment tab and its "Coming in Phase 4" placeholder are removed,
  leaving the standalone GUI with three tabs (Search, Library, Citation
  Graph). Enrichment actions will live inside the Library surface (TODO 106,
  a separate build) rather than as their own tab.
- **The standalone shell no longer reserves empty side panes** (compass
  2026-09-10, responsive fix). `views.index` now declares the shell's
  Console/Files/Viewer panes unused, so a standalone Scholar page renders
  full-width instead of beside a large empty gutter (the gutter is the
  scitex-ui workspace shell's side panes, which Scholar has no content for).
  A `<768px` media query collapses Scholar's two-column `.app-container`
  (sidebar + main) to a single stacked column so the page is usable at mobile
  width rather than overflowing.

## [1.11.0] - 2026-09-07

### Added
- **`scitex_scholar._django.views` refuses to import when the app is not in
  the host's `INSTALLED_APPS`**, raising `ImproperlyConfigured` that names the
  entry to add (`scitex_scholar._django.apps.ScholarEditorConfig`). On
  2026-09-05 prod mounted the views without the app, Django's template loader
  could not see `scholar/scholar.html`, and every logged-in request answered
  500 while anonymous probes were redirected to login and saw nothing. The
  refusal fires where the host's urlconf and `manage.py check` import the
  module. It is silent when the app registry is not yet ready (an early
  importer is unknown, not misconfigured).

### Changed
- **The docs workflow now CALLS the org reusable `rtd-sphinx-build` instead of
  re-implementing it**, retiring the PS-231 §1 exemption that had stood since
  2026-08-18. The exemption's own stated blocker — org-side `fail_on_warning`,
  `python_version` and `upload_artifact` inputs — was resolved by
  scitex-ai/.github#41. Behaviour is preserved deliberately: Python 3.11 (what
  `.readthedocs.yaml` pins), `-W` on pull requests only, the loop-breaker that
  skips the bot's own docs auto-commit, and the vendor-and-commit of
  `src/scitex_scholar/_sphinx_html/` — which stays in THIS repo, under its own
  `contents: write`, because that bundle ships inside the wheel.

- **The citation graph's 503 now says what to do about it.** All four
  `/api/graph/*` routes answered `{"error": "CrossRef API not configured"}` —
  the right status with half an answer, leaving a first-time user with no next
  step (measured 2026-09-02 as a standalone first-run blocker). The body now
  also carries `detail` (the graph reads a crossref-local HTTP API; scholar
  never opens the corpus itself), `fix` (set `SCITEX_SCHOLAR_CROSSREF_API_URL`,
  or install `crossref-local` for its default endpoint, then restart) and
  `setting`. One shared payload, so the four routes cannot drift into four
  explanations; `graph_health` keeps its `status` field and every route keeps
  503.

- **The citation graph and the standalone GUI now read the crossref-local
  endpoint from `SCITEX_SCHOLAR_CROSSREF_API_URL`**, the variable the metadata
  engine, `config/default.yaml` and the documented env table already used for
  the same endpoint. Before, the GUI/citation-graph path read a second name
  (`SCITEX_SCHOLAR_CROSSREF_LOCAL_API_URL`), so setting the documented one
  configured the metadata engine and left the citation graph unconfigured.
  The env table's claim that the variable pointed at `api.crossref.org` was
  wrong and is corrected: the public CrossRef REST URL is fixed in code.
  `resolve_env` accepts several legacy spellings in precedence order.
- **The crossref-local endpoint setting is now `SCITEX_SCHOLAR_CROSSREF_API_URL`**
  (was the bare `CROSSREF_API_URL`). A host such as scitex-hub defines this
  setting in its own settings module, where an un-namespaced name is one
  collision away from meaning something else; the new spelling is also the
  env-var name hub already exports for the same endpoint, so host and leaf
  agree on one name. The standalone settings module defines only the new name.

- **`_server.py` imports `hosts_to_allow` from scitex-app (`>=0.11.0`)** instead of
  carrying its own copy. Scholar wrote the first implementation (#137); it was
  copied verbatim into scitex-app and became the fleet's single one, with a
  public name from 0.11.0. The private copy and its five behaviour tests are
  gone; what remains here is the wiring.

### Deprecated
- **`SCITEX_SCHOLAR_CROSSREF_LOCAL_API_URL`** (and the older
  `CROSSREF_LOCAL_API_URL`), still read when `SCITEX_SCHOLAR_CROSSREF_API_URL`
  is unset, with one warning per process per name. Removed together with the
  other legacy env spellings (see `scholar-env-legacy-fallback-removal`).
- **The bare `CROSSREF_API_URL` Django setting.** Still read when the
  namespaced one is unset, with one warning per process naming both spellings,
  and removed in 1.12.0. Set both during the window if you must support both
  releases; the namespaced name wins when both are present.

### Fixed
- **The skills-quality gate had been skipping since 2026-05-01 and is now
  executed.** `tests/skills/test_skills_quality.py` passed `parents[1]` as the
  package root; that named the repository root while the file sat at
  `tests/`, and named `tests/` after it moved to `tests/skills/` (c978ba3).
  The scitex-dev helper answers an empty corpus with a lone `pytest.skip()`,
  and pytest exits 0 when everything skips, so the check reported success
  without grading anything for four months. The root is now found by walking
  up to `pyproject.toml`, and a new test FAILS (rather than skips) when the
  skill corpus cannot be found, so a future move goes red instead of quiet.

### Removed
- `.github/workflows/rtd-sphinx-build-on-ubuntu-latest.yml`, its PS-231
  exemption, and two PS-224 exemptions whose paths no longer existed (one had
  been stale independently of this change). An exemption whose path cannot
  match is dead config.

- **The bare-Django fallback in `scitex-scholar gui serve`.** When scitex-app
  was unimportable the launcher printed a note and ran plain `runserver` with
  no workspace shell. With the ALLOWED_HOSTS derivation now living in scitex-app
  too, that fallback would also silently drop the `0.0.0.0` handling — a second,
  quieter way to break. scitex-app is a hard member of the `[server]` extra
  (settings.py already hard-imports scitex_ui by the same reasoning), so a
  missing install now fails at import, where the cause is legible.

## [1.10.0] - 2026-09-02

MINOR, not patch. This release removes public API (`CitationGraphBuilder(db_path=)`,
`library db migrate`), renames a CLI option (`--db-path` → `--api-url`) and two
`/api/health` fields, moves the Django ORM to PostgreSQL, and flips the
`DJANGO_DEBUG` default. None of that belongs in a patch. It follows this repo's
precedent of shipping breaking surface changes in minors (the Flask→Django GUI
went 1.7.x → 1.9.0); a strict reading would call it 2.0.0, and that reading was
considered and not taken.

### Security
- **`DJANGO_DEBUG` now defaults to `"false"`** (#137). It defaulted to `"true"`,
  which selected `ALLOWED_HOSTS="*"` on an app with no authentication for any
  `gui serve` that forgot the env var. Flipping the default alone would have
  reintroduced the 400 that #126 fixed for `--host 0.0.0.0` — a bind-all server
  receives real interface addresses in the Host header, and `0.0.0.0` never
  matches them — so `--host 0.0.0.0` now contributes this machine's hostname
  and every interface IPv4 (read from the interfaces via `SIOCGIFADDR`, not from
  name resolution, which resolved to the wrong address inside a container).
  Standalone `/static/` is served through the staticfiles finders regardless of
  `DEBUG`; `urls.py` (what hub mounts) is untouched. Verified live on three
  arms; the interface-enumeration test derives its expected address by an
  independent method so it is not the implementation checking itself.

### Added
- **`/api/health` reports `version`** (#132), so "is this deployment running
  what we shipped?" is answerable over HTTP. Scholar served no version anywhere
  before; scraping the page for one produced a false positive off a CDN URL
  (`highlight.js/11.9.0`). Caveat carried in the docstring: the value comes from
  `importlib.metadata`, which is frozen at install time, so it is trustworthy for
  a deployed wheel and not for an editable dev checkout.
- **Tests now guard the urlconf shape hub authenticates** (#129): every entry
  must be a flat `URLPattern`, because hub gates the leaf by wrapping each
  callback in `login_required`, and a nested `include()` would publish its
  routes unauthenticated. Includes a positive control that builds an
  `include()` and asserts the predicate rejects it.

### Fixed
- **The local test run tests THIS checkout** (#130). `pythonpath = ["src"]` in
  pytest config plus a session-start guard that compares the imported module
  PATH (never `__version__`) against the checkout and aborts (exit 3) on a
  mismatch. Before this, a bare `pytest` imported whatever wheel the ambient
  interpreter held — an older wheel went red and exposed it; an equal-or-newer
  one would have gone green against code the branch did not contain. CI never
  saw it and cannot: it installs the branch.
- **`scitex-ui>=0.19.0`** (#131): the shared shell hardcoded `<html lang="en">`,
  which is where a screen reader takes its pronunciation rules. Scholar does not
  call `shell_context()`, so it depends on the template-level default; verified
  on a real response from the published wheels. Two stale prose claims deleted
  in the same change — one of them a pinned "verified against scitex_ui 0.17.0"
  that had been quoted as a measurement while 0.18.0 was installed.

### Changed
- **Scholar's own state moved off local database files and onto the shared
  store (`scitex_dev.store`).** Fleet ruling, 2026-08-29: storage is the
  per-host PostgreSQL, reached through the shared primitive.
  - The **library index** (`library db build/lookup/list`) no longer writes
    `<library_root>/index.db`. Rows live in the `scholar_library_index` table,
    keyed by `(library_root, paper_id)` so one store can serve every library on
    the host. Papers that disappear from `MASTER/` are HIDDEN rather than
    deleted, and a later rebuild un-hides them.
  - The **JCR impact-factor table** moved to `scholar_impact_factor`. This also
    fixes the lookup outright: `DEFAULT_DB` resolved to a path OUTSIDE the
    repository after the monorepo split, so every impact-factor lookup had been
    failing silently. `build_database.py` now loads a JCR Excel export into the
    store and stamps each row with the JCR edition it came from, instead of
    re-deriving the year from a filename at read time.
  - The **Django ORM** points at `scitex-primary:55432/scitex`, overridable per
    field via `SCITEX_SCHOLAR_DB_*`.
- **The citation graph talks to crossref-local over HTTP only.** Scholar no
  longer opens crossref-local's data files itself; the package that owns that
  corpus is the one that reads it. `CitationGraphBuilder(db_path=...)` is gone
  — pass `api_url=`, or leave it unset and let the endpoint be resolved from
  `SCITEX_SCHOLAR_CROSSREF_LOCAL_API_URL`. The GUI's `--db-path` option is now
  `--api-url`, and `/api/health` reports `api_available` / `api_url` in place
  of `db_available` / `db_path`.

### Removed
- **`library db migrate`.** It managed a schema version inside an index file.
  The store owns schema declaration, so there is nothing left for it to do.
- **`citation_graph/database.py`** and the local-file citation-graph mode.
- **`cli/_library_index.py`** — an orphaned second implementation of the `db`
  subcommands whose `register_subparser` was never called from anywhere.
- **`sql-manager` and `sqlalchemy` dependencies**, which existed only for the
  previous JCR backend. `scitex-dev` becomes a core dependency in their place.

### Fixed
- **`Scholar.enrich_papers()`'s impact-factor path was dead code.** It called
  `ImpactFactorEngine.enrich_papers()`, a method that has never existed; the
  resulting `AttributeError` was caught and logged as "JCR engine unavailable
  ... falling back to calculation method" — a fallback that does not exist
  either. It now enriches papers, mirroring the pipeline's implementation.

## [1.9.0] - 2026-08-23

### Added
- **`SCITEX_SCHOLAR_ALLOWED_HOSTS`** (comma-separated) for deployments the bind
  address alone does not cover -- a reverse proxy passing a DNS name, a MagicDNS
  name, several addresses at once.

### Changed
- **The Django UI renders inside scitex-ui's shared workspace shell.** scholar was
  the only leaf shipping its own `<html>` document; it now extends
  `scitex_ui/standalone_shell.html` like scitex-storage, scitex-writer and
  figrecipe, so it picks up the shared frame and theme. Block names were verified
  against the installed scitex-ui, not the source tree.
- The page title comes from `app_label`, which reads `SCITEX_APP_MODE`, so the
  browser tab alone distinguishes a hub-embedded instance from a standalone one.

### Fixed
- **Serving on any non-loopback address answered 400 to every request.**
  `ALLOWED_HOSTS` was a hardcoded loopback-only list with no way to extend it, so
  `gui serve --host <addr>` started cleanly, printed a correct-looking URL, and
  then rejected every caller with nothing in the banner to suggest why.
  `--host` now contributes its own address, and `ALLOWED_HOSTS` switches on
  `DEBUG` (operator ruling): `["*"]` in development, loopback plus the explicit
  list otherwise. ANY DEPLOYMENT MUST SET `DJANGO_DEBUG=false` -- the permissive
  branch is the default branch and this app has no authentication of its own.
- **A template comment rendered as visible text across the top of the UI.**
  Django strips `{# ... #}` only on a SINGLE line; a multi-line one is emitted
  verbatim, and this template had a six-line explanatory comment above the
  stx-mount marker. Now `{% comment %}`. Found by the operator looking at the
  running page -- no test caught it, because the suite asserted that the right
  things were PRESENT and nothing asserted that wrong things were ABSENT.
- The GitHub Release step of the release pipeline no longer depends on the
  self-hosted runner's `gh` CLI, which aborts on a machine-local config before it
  ever reads its token.

### Internal
- Two regression tests pin that no raw template syntax reaches the browser, the
  second acting as a control so the pair cannot pass by rendering nothing.

## [1.8.0] - 2026-08-23

### Added
- **The Django UI can be mounted under a path prefix.** Previously the app
  only worked at the site root: client code built root-absolute URLs
  (`/api/graph/...`) that 404 under any mount, and one call was
  prefix-*lucky* -- `fetch('api/search')` resolved correctly at `/scholar/`
  and broke at `/scholar`. The server now declares its mount point via
  scitex-app's `stx-mount` contract (`<meta name="stx-mount">`, fed by
  `mount_prefix(request)`), and every request joins it explicitly. Verified
  by booting the app at `/scholar/`, not by inspection (#113, #118).
- **Package search in the standalone GUI's Search tab** (#95).

### Changed
- **Design tokens come from scitex-ui instead of being shadowed locally.**
  Seven token definitions that silently overrode the shared theme were
  removed, so the app follows the ecosystem's light/dark palette (#115).
- The GUI adopts scitex-app's shared guarded launcher (#102), and the
  scitex-app dependency is now hard rather than silently optional (#111).

### Fixed
- **Every on-disk MCP handler raised `KeyError: 'scholar_dir'`.** Both
  scholar-directory helpers read `path_manager.dirs["scholar_dir"]`, a key
  that does not exist -- only the `.scholar_dir` attribute does. Nine call
  sites in `_mcp/handlers.py` and four in `mcp_server.py` failed before
  doing any work (#120).
- **An API key set exactly as the documentation instructs was ignored.**
  Scholar's own environment variables are now read under the documented
  `SCITEX_SCHOLAR_` prefix, with a deprecation warning on the legacy names
  (#109).
- **The app tile advertised version 0.1.0 while the package shipped 1.7.1.**
  The manifest declared a hand-written `version` that had drifted; it now
  derives from the installed distribution (#119).
- Importing a `_cli/*` group module first crashed on a cold interpreter --
  a `_cli/* <-> _cli_main` import cycle (#108).
- OA detection and journal normalization no longer crawl OpenAlex on the
  request hot path (#96, #97).
- `verify-cites` now requires a real identifier before classifying a
  citation VERIFIED; a title match alone was not enough (#81).
- The AGPL-3.0 "How to Apply" template text says **only**, matching the
  project's declared `AGPL-3.0-only` license (#66).

### Internal
- Test guards that were passing without testing anything: the import-graph
  guard parsed with `ast` instead of failing open (#114), and the design
  token guard now scans the template (where 11 tokens are used) and
  resolves `@import` instead of globbing a directory (#116, #117).

## [1.7.1] - 2026-07-14

### Fixed
- **Generated BibTeX files could be unparseable when a header comment contained
  a raw `@`.** BibTeX parsers locate entries by scanning for `@` and do not
  treat `%` as a comment introducer, so an `@` in a generated header line (an
  `@`-bearing source filename, an email address) was read as the start of a
  malformed entry and aborted the parse of an otherwise valid file. All writers
  now route their output through a single `sanitize_bibtex_comments()` choke
  point, which neutralizes `@` inside `%` lines while leaving entries and field
  values untouched.

### Changed
- `storage/BibTeXHandler.py` (previously 1155 lines) is split into mixins under
  `storage/_bibtex/` — parsing, writing, merging and project bibliographies —
  with `BibTeXHandler` as the thin composed class. Purely internal: the public
  import (`from scitex_scholar.storage import BibTeXHandler`) and the full method
  surface are unchanged.

## [1.7.0] - 2026-07-13

### Added
- **Top-level facade for the search internals that downstream consumers
  depend on.** `ScholarSearchEngine` and `SearchQueryParser` are now
  importable directly from the package root
  (`from scitex_scholar import ScholarSearchEngine, SearchQueryParser`),
  so consumers can migrate off deep-internal paths
  (`scitex_scholar.search_engines.ScholarSearchEngine`,
  `scitex_scholar.pipelines.SearchQueryParser`). The deep paths keep
  working unchanged. A new import-contract regression test
  (`tests/integration/test_hub_import_contract.py`) asserts both the deep
  paths and the facade resolve, so any future relocation of these symbols
  fails loudly in CI rather than silently degrading a downstream consumer
  (e.g. scitex-hub's scholar_app, which deep-imports these).

## [1.6.1] - 2026-07-13

### Fixed
- **GUI: the Alt+I / Ctrl+I element inspector now loads.** The Django
  migration installed `scitex_ui` as an optional app for the shared
  workspace-shell assets but never wired its
  `ElementInspectorMiddleware`, so the visual DOM-debugging overlay
  silently did nothing. The middleware is now appended to `MIDDLEWARE`
  whenever `scitex_ui` is importable, matching the existing guarded
  `INSTALLED_APPS` append.

## [1.6.0] - 2026-07-12

### Changed
- **GUI: migrated the standalone browser interface from Flask to Django**,
  following `scitex-writer`'s reference pattern (`scitex_app.run_standalone`
  for the standalone server, guarded optional `scitex_ui` import for the
  shared favicon convention). The `scholar gui {open,serve,status,stop}`
  CLI surface is unchanged; only the backend swapped. Port 31297 unchanged.
  The Flask dependency is removed entirely (`django>=4.2` +
  `scitex-app>=0.2.8` replace it in the `[server]` extra). This is a
  standalone-only change -- it does not touch or replace scitex-hub's
  separate, independently-versioned `scholar_app`.

## [1.5.2] - 2026-07-12

### Fixed
- `verify-cites`: a bare `eprint` (no `doi`) BibTeX/BibLaTeX field --
  what arXiv's own "export citation" produces -- was checked only as a
  boolean gate, then discarded, falling through to a keyword-based
  title search that could non-deterministically miss the real paper
  and cascade to an unreliable CrossRef title-search fallback (verified
  in one run, unverified in another). `eprint` is now canonicalized to
  an arXiv DOI and routed through the deterministic `id_list` lookup.
- `verify-cites`: `VERIFIED` now requires the resolution to have gone
  through a real identifier (doi/arxiv-id/corpus_id), never a bare
  title match, no matter how high the title-similarity score.
  CrossRef/OpenAlex's title index is not guaranteed stable across
  identical queries, so a title/author/year fuzzy match (reachable by
  any identifier-less citation) is not deterministic evidence.
  `ResolvedRef` gained `identifier_based: bool`; a title-only match now
  caps at `UNVERIFIED` with a provenance note explaining why.

## [1.5.1] - 2026-07-12

### Fixed
- `ArXivEngine._search_by_doi` queried arXiv's API with the wrong field
  (`search_query=id:"..."`, a free-text search that silently returns
  zero entries for exact-ID lookups) instead of `id_list` (arXiv's
  documented direct-fetch parameter). Every DOI-form arXiv citation --
  the single most common citation form in ML/CS manuscripts -- fell
  through to the not-found fallback and could never classify VERIFIED
  in `verify-cites`, independent of the 1.5.0 `_std()` fix. Live-verified:
  a real arXiv DOI and a bare eprint id both now classify VERIFIED.
- `scitex_scholar.gui.launch()` crashed on startup with
  `KeyError: 'scholar_dir'` -- `PathManager.dirs` never had that key; the
  scholar root is exposed as the direct attribute `path_manager.scholar_dir`.
  The Scholar GUI (Flask app for browsing/managing the paper library) is
  reachable again.

## [1.5.0] - 2026-07-12

### Added
- `verify-cites`: resolve every `\cite` key in a manuscript to a real
  source (CrossRef/OpenAlex/ArXiv/SemanticScholar) and gate on the
  result. Classifies each citation as verified / unverified / stub /
  hallucinated / unlinked. Available as
  `from scitex_scholar.verify_cites import verify_cites, compute_exit_code`
  and `python -m scitex_scholar.verify_cites <manuscript_dir> [options]`
  (not yet wired into the `scitex-scholar` CLI group, pending a
  `_cli_main.py` file-size-gate refactor).
- `verify-cites --emit-clew` now saves a clew-ingestible
  `citations/v1` sidecar (`{"schema": "scitex-clew/citations/v1", ...}`)
  via `stx.io.save` instead of importing/calling `scitex_clew` directly,
  keeping scholar clew-agnostic per the ecosystem's acyclic-deps
  decision (2026-07-02).

### Fixed
- `verify-cites`'s resolver (`_std()`) read the wrong metadata dict
  shape (flat `title`/`doi` instead of the real engines' nested
  `basic.title`/`id.doi`), so it could never classify a citation as
  VERIFIED via any online path -- every real, correctly-cited paper
  silently degraded to UNVERIFIED. Fixed, with a guard so a
  not-found title-search echo (CrossRef/OpenAlex/ArXiv's
  `_create_minimal_metadata` fallback) cannot self-match into a false
  VERIFIED. Live-verified against a real DOI (now resolves VERIFIED)
  and a fabricated title (still resolves to no hit).
- `ScholarAuthManager` no longer hard-fails with `AuthenticationError`
  when no institutional auth provider is configured -- open-access
  paper fetches (arXiv, etc.) now proceed anonymously instead of
  blocking every browser-based download behind an OpenAthens/EZProxy/
  Shibboleth login nobody set up.
- Journal-name sanitization in `update_symlink()` no longer crashes
  with `AttributeError` (`path_manager._sanitize_filename` was never a
  real method) -- `paper fetch --project <name>` now actually creates
  the project symlink for papers with a journal name, instead of
  silently reporting success while skipping the link.

## [1.4.4] - 2026-07-11

### Fixed
- `ensure_workspace` is now exported at the package top level
  (`from scitex_scholar import ensure_workspace`). Previously missing from
  `__all__`/the lazy-import map, so the name silently resolved to the
  submodule instead of the function, breaking any caller expecting a
  callable (scitex-hub prod incident: scitex-template's
  `clone_scitex_minimal` -> `TypeError: 'module' object is not callable`).
- Search result `title`/`abstract` fields are now sanitized of raw
  JATS/HTML markup (`<jats:p>`, `<scp>...</scp>`, `<jats:title>`, ...) at
  `standardize_metadata()`, the single choke point every metadata engine
  (CrossRef, CrossRefLocal, OpenAlex, PubMed, Semantic Scholar, arXiv, ...)
  funnels through. Previously these tags leaked into consumer UIs
  (reported by the scitex-hub webapp).

## [1.4.1] - 2026-05-27

### Fixed
- `scitex-dev ecosystem audit-all` is now fully clean (0 errors, 0 warnings).
  - **MCP §6**: declared `[tool.scitex_dev] mcp_parity_exempt` — scitex-scholar
    is a service/workflow package whose MCP tool surface intentionally differs
    from its pure-function public API.
  - **PA-305**: moved type-hint-only `playwright.async_api` imports (728
    modules, incl. ~708 Zotero-style translators) under `if TYPE_CHECKING:`;
    added `capture_debug_artifacts_async` to the 16 modules that genuinely
    drive a browser (auth/browser infra + translator demos).

### Changed
- Require `scitex-browser>=0.1.15` (first release exporting
  `capture_debug_artifacts_async`).

## [1.4.0] - 2026-05-09

### Added — Library workflow

- **`library refresh [PROJECT] [--sync HOST]`** — one-button maintenance
  umbrella: reconcile `container.projects` ↔ filesystem symlinks, then
  regenerate every readable name (`PDF-NN_CC-..._IF-..._...`) via the
  canonical `LibraryManager.update_symlink`, then optional rsync push
  to one or more remote hosts. Each refresh + sync is recorded in
  `library/<project>/info/project_metadata.json`. Subsumes the
  previous `reconcile-projects` and `refresh-symlinks` standalone
  commands (removed; helpers remain as Python API).

- **`library list [PROJECT]`** — positional project arg auto-enables
  per-paper detail (still configurable via `-v` / `-vv` / `-vvv`).

- **`library bind PROJECT PROJECT-DIR`** — single-symlink view of the
  home library inside a project repo
  (`<project-dir>/.scitex/scholar/library/<project>` → `~/.scitex/scholar/library/<project>`).
  No data movement, no MASTER passthrough. `--unbind` removes the
  symlink. Verbless shorthand `library <project> <project-dir>`
  triggers when `<project>` already exists in home.

- **`library sync HOST [--remote-path PATH] [--pull] [--delete]`** —
  rsync the library to/from a remote host. `--remote-path` overrides
  the default `.scitex/scholar/library/[<project>/]`; `--copy-links`
  (default) follows symlinks for self-contained remote dirs.

- **`library export PROJECT --format <bibtex|tarball|flat-pdfs|zotero>`** —
  portable export. Default location:
  `~/.scitex/scholar/exports/<project>-<ts>.<ext>` (or under
  `<project-dir>/.scitex/scholar/exports/` when bound).

- **`library audit-files [--project P] [--no-rehash]`** — verify
  recorded files against disk: missing / orphan / hash_mismatch.
  Reads the new `metadata.path.files` registry (role + sha256 + size +
  added_at + source) populated by `paper fetch --pdf-*`.

- **`library zotero {import, export, diff}`** — bidirectional Zotero
  migration scaffold (engine in `integration/zotero/local_migrator.py`
  was already present; CLI verbs landed). **Marked as future work**
  — verify on a real round-trip before relying on it; tracked in
  `GITIGNORED/TODO.md`.

- **Categorized `--help`** at top level (`[Workflow] / [Dev]`) and on
  the `library` group (`[Daily] / [Layout] / [Share] / [Database]`),
  via a private `_CategorizedGroup` Click subclass.

### Added — Paper fetch (manual PDF import)

- **`paper fetch --pdf-main <path>`** (back-compat alias `--pdf`) —
  skip the browser/download stack and consume a user-provided main
  PDF. Metadata enrichment from `--doi`/`--title` still runs.
- **`paper fetch --pdf-supple <path>` (repeatable)** — supplementary
  files placed at `MASTER/<id>/supple-<original_name>`.
- **`paper fetch --attachment <path>` (repeatable)** — attachments
  placed at `MASTER/<id>/additional-<original_name>`.
- **`--doi` accepts URL form** — `https://doi.org/...`,
  `http://dx.doi.org/...`, `doi:10.x/y` all normalize.
- **DOI auto-extraction from PDF page-1** when `--pdf-main` is given
  without `--doi`/`--title`.
- **DOI mismatch warning** — after a `--pdf-main` import the page-1
  DOI is checked against `metadata.id.doi`; mismatch is logged
  loudly. Catches the kind of file-swap that crossed Maturana 2020 ↔
  Karoly 2019 last session.
- **Main PDF immutability** — `_step_07_import_files` `chmod 444`s
  the main PDF on import (Zotero-style: canonical record-of-paper
  stays read-only; annotated copies live alongside). Recorded as
  `"immutable": true` in `metadata.path.files`.

### Added — Browser-watch import (`library open-urls --watch`)

(The browser-side improvements landed across this session — listed
here for completeness; underlying engine already merged.)

- Tab-origin matching: every tab's `paper_id` is cached so a download
  from a known tab maps to the right paper without filename guessing.
- Popup tab inheritance via `Page.opener()` (publisher download
  buttons that spawn a new tab now carry the parent's paper_id).
- Dual watch dirs: Playwright's intercepted dir
  (`~/.scitex/scholar/cache/chrome/playwright_downloads/<session>/`)
  AND `~/Downloads`, so WSL→Windows mounts that block inotify don't
  prevent detection.
- SSO cookie injection: `~/.scitex/scholar/cache/auth/<provider>.json`
  is loaded and injected into the Playwright context before
  navigation, so paywalled URLs hit the authenticated session.
- Live event pump via `page.wait_for_timeout(1000)` (sync Playwright
  needed an explicit pump; events were arriving only on browser
  close).
- Colored output via `scitex-logging`; debug log file at
  `~/.scitex/scholar/cache/debug/watch_sessions/<session>/session.log`.
- Human-readable labels (`Smith 2020 Scientific Reports`) instead of
  paper-ids in user-facing log lines.

### Fixed

- **`.github/workflows/publish-pypi.yml`** — workflow YAML was
  malformed (duplicate keys + `needs: build` referencing a
  non-existent `build` job), so every push to `develop` triggered a
  zero-second failed run. Restructured into three sequenced jobs
  (`build` → `publish` → `release`) with consistent `inputs.version
  || github.ref` resolution; `release` job tolerates re-runs via
  `gh release create … || gh release upload --clobber`.
- **`_step_01_normalize_as_doi`** — accept `doi:`/`https://doi.org/`/
  `http://dx.doi.org/`/`https://www.doi.org/` URL forms; trim
  query/fragment.

### Internal

- New `metadata.path.files` registry (list of
  `{role, name, sha256, size, added_at, source, immutable}` entries)
  is the source of truth for `library audit-files`. Legacy
  `metadata.path.{pdfs, supplementary_files, additional_files}` are
  kept in sync for back-compat readers.

## [1.3.1] - 2026-05-06

### Added
- **`scitex_scholar._mcp_server`** — FastMCP server exposing every handler in
  `_mcp.all_handlers` as a `scholar_<verb>_<noun>` MCP tool, plus the per-§5
  required `scholar_skills_list` / `scholar_skills_get` introspection tools.
  Discoverable as `scitex_scholar._mcp_server.mcp` by `scitex-dev ecosystem
  audit-mcp-tools`. Replaces the legacy `scitex_scholar.mcp_server` (still
  shipped, deprecation-warning-only).

### Fixed (skills audit clearance)
- **§1d vocabulary**: `lookup` moved from `nouns` to `transitive_verbs` in
  `.scitex/dev/cli-audit-dict.yaml` (was `verbs`, which is not a key the
  auditor recognises). `library db lookup` now passes §1d.
- **§2 read-verb `--json`**: added `--json` flag to `skills get`.
- **§11 argparse residue**: replaced the only remaining `argparse.Namespace`
  use in `_cli_main.py` with `types.SimpleNamespace` (compat shim for
  `pdf_highlight._cli.run` which still takes a Namespace-shaped object).
- **SK109**: renumbered skill leaves so `05_mcp-tools.md` exists at the
  expected slot (was `09_mcp-tools.md`); `api-overview` shifted to `06`.
- **PS204**: extracted Click app from `__main__.py` to `_cli_main.py` so the
  test mirror `tests/scitex_scholar/test__cli_main.py` resolves to a unique
  src file (was: 3 `__main__.py` files share basename, regex blind spot).
  `__main__.py` is now a thin shim.

### Known (architectural divergence — won't fix)
- audit-mcp-tools §6 reports 12 Python APIs without MCP-tool matches and 24
  MCP tools without Python-API matches. The two surfaces are deliberately
  different shapes: the Python API exposes facade classes (`Scholar`,
  `Paper`, `Papers`, `ScholarConfig`), the MCP API exposes per-operation
  tools (`scholar_search_papers`, `scholar_resolve_dois`, …). Aligning them
  would require collapsing the API or fragmenting the MCP surface — neither
  is desirable.

## [1.3.0] - 2026-05-06

### BREAKING — CLI noun-verb grammar refactor

The CLI top-level commands have been regrouped under noun-verb groups to comply
with the SciTeX subcommand grammar standard
(`~/.claude/skills/scitex/general/03_interface_02_cli/02_subcommand-structure-noun-verb.md`).

The pre-1.3.0 top-level forms still work but emit a one-line `DeprecationWarning`
on stderr and will be **removed in 1.4.0**.

#### Migration

| Old (deprecated, emits DeprecationWarning) | New (1.3.0+)                                 |
|--------------------------------------------|----------------------------------------------|
| `scitex-scholar single …`                  | `scitex-scholar paper fetch …`               |
| `scitex-scholar parallel …`                | `scitex-scholar paper fetch-batch …`         |
| `scitex-scholar bibtex --bibtex …`         | `scitex-scholar bibtex import --bibtex …`    |
| `scitex-scholar highlight …`               | `scitex-scholar pdf highlight …`             |
| `scitex-scholar link-project-tree …`       | `scitex-scholar library link-project-tree …` |
| `scitex-scholar materialize …`             | `scitex-scholar library materialize …`       |
| `scitex-scholar dematerialize …`           | `scitex-scholar library dematerialize …`     |
| `scitex-scholar db {build,migrate,lookup,list,audit}` | `scitex-scholar library db {build,migrate,lookup,list,audit}` |
| `scitex-scholar mcp {start,list-tools,doctor,install}` | _(unchanged — already noun-verb)_ |

Old and new forms route to the same handler, so behaviour is identical.

### Added (CLI ecosystem compliance)

- **Click migration** — CLI rewritten in Click (was: argparse). Matches the canonical SciTeX framework; unlocks shared infrastructure (`--help-recursive`, ecosystem-wide `--json`).
- **Cold-start latency** — `import scitex_scholar` is now ~64ms (was 4.5s) via PEP 562 lazy `__getattr__` in `__init__.py`. Tab-completion latency drops by ~70×.
- **Universal flags at top level**: `-V/--version`, `--help-recursive`, `--json`.
- **New top-level commands**:
  - `list-python-apis` — print public callables in `scitex_scholar.__all__`.
  - `skills {list, get, install}` — list / read / install bundled skill leaves.
- **Per-leaf flags**:
  - Mutating verbs (`paper fetch`, `paper fetch-batch`, `bibtex import`, `pdf highlight`, `library link-project-tree`, `library materialize`, `library dematerialize`, `library db build`, `mcp start`, `mcp install`): `--dry-run`, `--yes/-y`.
  - Read verbs (`mcp list-tools`, `library db list`, `library db lookup`, `library db audit`, `skills list`, `list-python-apis`): `--json`.
  - Every leaf has a concrete `Example:` block in `--help`.
- `.scitex/dev/cli-audit-dict.yaml` — vocabulary entries for `bibtex`, `pdf`, `lookup`, `dedupe`.

### Fixed

- **PS102** — Removed orphan visible `./scitex/` directory at repo root (held a stale `clew.db`; the live state lives in hidden `.scitex/`).
- **PS204** — Renamed `tests/scitex_scholar/cli/test_noun_verb_grammar.py` → `tests/scitex_scholar/cli/test___main__.py` to mirror its src file.

## [1.2.4] - 2026-05-06

### Fixed
- **CLI no-args UX**: `scitex-scholar` (no subcommand) now prints help and exits 0
  instead of `error: the following arguments are required: command` (exit 2).
- **CLI prog name**: was `python -m scitex.scholar` (legacy/wrong namespace);
  now `scitex-scholar`, matching the installed entry point.
- **Sphinx strict build**: 38 warnings → 0. Adds previously-unlinked toctree
  entries (`api/index`, `cli`, `mcp`, `quickstart`, `semantic_highlight`),
  fixes Numpy-style docstring formatting in `Papers.filter`, `Papers.sort_by`,
  `Scholar.__init__`, `apply_filters`, `ScholarConfig.__dir__/__getattr__`.
- **`.readthedocs.yaml`**: `fail_on_warning: false` → `true` to prevent regression.

### Added
- **CLI `scitex-scholar mcp list-tools`**: print the MCP tool names this package
  registers (`scholar_*`) without starting the server. Introspection helper.

### Changed (community-project compliance)
- Drop `__email__` from `scitex_scholar.__init__`; scrub `ywatanabe@scitex.ai`
  from package-shipped READMEs and the BibTeX export comment header (CLA legal
  block in `CLA.md` retained).
- README skill links now point at the published RTD pages instead of internal
  `src/scitex_scholar/_skills/...` paths that don't resolve for pip-installed
  users.
- README CLI examples standardized on `scitex-scholar <subcommand>` form.
- Drop duplicate skill leaves under `_skills/scitex-scholar/`: merged
  `06_quick-start.md`, `07_python-api.md`, `08_cli-reference.md` content into
  the canonical `02/03/04` leaves.
- `_skills/scitex-scholar/05_api-overview.md`: drop redundant `scitex-scholar`
  tag (slug-form-only per SK710).

## [1.2.1] - 2026-04-21

### Fixed

- **`db build` no longer fails with a uniqueness violation on `papers.doi` when multiple MASTER entries have `doi=""` (empty string).** The unique-DOI constraint treated an absent DOI as distinct per row, but empty string is a real value and multiple of them collided. `_row_from_metadata` now normalizes empty and whitespace-only DOI / arxiv_id / pmid to `None` before insert, matching the semantic intent ("no ID"). Regression test added.

## [1.2.0] - 2026-04-21

### Added

- **CLI `db dedupe`** — resolve duplicate-DOI entries in MASTER. Scores candidates by a reproducible rubric (`+10` PDF, `+1` per populated `basic.*` field, `+1` per populated `id.*` field, `+log(1+citation_count)` capped at 5, `mtime` tiebreaker). Losers move to `MASTER_quarantine/<paper_id>/` by default (reversible) or can be `--hard-delete`d. Dry-run by default; `--apply` executes. Output shows per-group scores so users see *why* each winner was picked. Idempotent on re-run. Completes the audit → dedupe → build workflow surfaced by issue #12. (PR #15)

## [1.1.2] - 2026-04-21

### Fixed

- **Atomic `metadata.json` / `tables.json` writes** (`PaperIO.save_metadata`, `PaperIO.save_tables`). Previous implementation was a plain `open("w") + json.dump`, which left behind truncated files if the process was killed mid-write. One such victim (paper_id `3DD203D4`) was surfaced by `db audit`. New implementation writes to a `.tmp` sibling, `flush` + `fsync`, then `os.replace`s into place — readers always see either the previous valid JSON or the new valid JSON, never a half-written file. 8 unit tests cover roundtrip, overwrite, mid-write crash simulation, and cleanup-on-failure.

## [1.1.1] - 2026-04-21

### Added

- **CLI `db audit`** — read-only library anomaly report (closes #12). Walks `MASTER/` and decorated symlinks, reporting duplicate DOIs, unparseable `metadata.json`, missing/unreferenced PDFs, missing DOIs (informational), and orphaned decorated symlinks. Human-readable by default; `--json` for tooling. Exits `0` always unless `--strict` is passed. Pure filesystem read; no DB writes. Unblocks users whose `db build` raises on duplicate DOIs — they can audit first, fix, then rebuild.

## [1.1.0] - 2026-04-21

### Added

- **CLI `link-project-tree <dir>`** — creates `<dir>/.scitex/scholar/library → ~/.scitex/scholar/library/` as an idempotent absolute symlink. `--force` replaces a differing target. See [ADR-100](docs/adr/0100-project-tree-link.md). (PR #4)
- **CLI `materialize <link_path> --bib <bib>`** — replaces a library-symlink with a real directory containing only the `MASTER/<paper_id>/` subtrees for DOIs cited in `<bib>`. Useful for tarball handoff. (PR #5)
- **CLI `dematerialize <path> [--target <dir>]`** — inverse of `materialize`: deletes the real directory and replaces it with a symlink to `~/.scitex/scholar/library` (or `--target`). (PR #5)
- **CLI `db {build, migrate, lookup, list}`** — Zotero-style index at `<library_root>/index.db` for fast paper lookup. Schema v1 exposes `paper_id, doi, arxiv_id, pmid, title, year, venue, is_oa, authors_json, abstract, citation_count, updated_at`. Consumers read the index file directly — no Python dependency on `scitex-scholar`. (PR #6)
- **ADR-100** documenting the project-tree link + materialize lifecycle (filesystem-as-API contract, additive-only `metadata.json` schema, `MASTER/<paper_id>/` layout). (PR #4)
- `[tool.pyright]` configuration in `pyproject.toml` with `typeCheckingMode = basic`, targeted excludes, and justified rule suppressions for the false-alert-dominated categories on this codebase. (PR #8)
- `Part of SciTeX` / Four Freedoms footer to README.

### Changed

- `library-index-db` (PR #6): `build()` now **fails loudly** on duplicate DOIs in MASTER instead of silently overwriting (the previous `INSERT OR REPLACE` masked library corruption).
- `library-index-db` (PR #6): `build()` now writes to a temp file and atomically swaps, so a failed rebuild preserves the existing DB.
- Repo-wide ruff cleanup: 806 → 0 errors. 27 real bugs fixed (missing `import re` in `dpla.py`; classmethod `self.` → `cls.__name__` in `registry.py`; `TYPE_CHECKING` imports for `Paper`/`Papers`/`OAResult`; duplicate dict key in `OpenAlexEngine`; redefined functions in `manual_download_utils`; `type() ==` → `type() is` in `_CascadeConfig`; etc.). (PR #7)
- Repo-wide pyright cleanup: 1,577 → 0 errors with `basic` mode + real fixes across 49 files. (PR #8)

### Fixed

- `core/_mixins/_savers.py`: broken relative import `..storage` → `...storage` (would have raised `ImportError` at module load on any live path). (PR #8)
- `core/Papers.py`: bibtex parsing body incorrectly nested inside an `if "year" in fields:` guard — restored correct flow. (PR #8)

### Removed

- Dead ZenRows proxy code path — `use_zenrows_proxy` was a threaded constructor parameter that never evaluated truthy; import of a non-existent `browser/remote/ZenRowsProxyManager` module lived behind the `if` branch. Removed the parameter from `ScholarBrowserManager.__init__` and its two CLI call sites.
- Broken `impact_factor/estimation/` subtree — imported a non-existent `fetchers` module; `ImpactFactorCalculator` was unreachable in practice. The live `impact_factor/ImpactFactorEngine.py` and `impact_factor/jcr/` are unaffected.
- Hidden `metadata_engines/.combined-SemanticScholarSource/` backup directory.

[1.1.0]: https://github.com/scitex-ai/scitex-scholar/compare/v1.0.1...v1.1.0

### Fixed
- **#94 — search placeholder is now example-driven.** The database-search
  field showed the generic "Enter keywords…", which did not tell a researcher
  whether to type a title, author, DOI, or concept. It now leads with a
  concrete example ("e.g. graph neural networks for molecular property
  prediction"), matching the in-repo convention the DOI field already uses
  ("e.g. 10.1038/s41586-020-2008-3"). Guarded by
  `test_search_placeholder_is_clear_and_example_driven`.

### Fixed
- **Mobile search form: query input and "Search databases" button now stack
  full-width on a 390px viewport.** The input + button shared a flex *row*
  inside `.input-wrapper`, leaving the query input ~182px wide with its
  placeholder visibly truncated; the stacked `.form-group` also right-aligned
  at intrinsic width (~207px) because `_forms.css`'s desktop
  `.graph-form .form-row { align-items: flex-end }` won the cascade over
  `_layout.css`'s mobile `.form-row { align-items: stretch }` (equal
  specificity, `_forms.css` loads last in the `@import` chain). The fix:
  below 768px the `.input-wrapper` stacks vertically (input full-width,
  button full-width beneath it) and a matching-specificity `.graph-form
  .form-row { align-items: stretch }` override in `_forms.css` makes the form
  groups fill the card width. Desktop is unchanged (825px input, button on
  the same row). Guards: `test_search_input_button_stack_vertically_on_mobile`
  + `test_mobile_form_row_stretches_groups_full_width`.

### Added
- **PWA installability for the standalone Scholar app.** A Web App Manifest
  (`scholar/pwa/manifest.json`), theme-color meta, apple-touch-icon, and
  generated brand icons (192px, 512px, 180px) so the app is installable on
  desktop and mobile. No service worker — the app is stateless; offline
  caching is a separate product decision. No shared-shell change; Scholar
  declares its own PWA head in its template.

### Changed
- **#95 — Search submit is now a visually distinct primary action.** The
  "Search databases" button previously shared `class="btn-build"` with the
  "Build Graph" button (and per-row actions), so the primary action had no
  visual distinction. It now carries its own `.btn-primary` class: the
  scitex-ui `--accent` token (theme-aware — light + dark both resolve from
  `theme.css`), a 44px touch-target minimum, and slightly heavier weight/padding
  than the secondary `.btn-build`. No shared-shell change; no service worker.
  The mobile media rule (`.input-wrapper .btn-build`) now also covers
  `.btn-primary` so the full-width stacked layout on 390px is preserved.
  Guards: `test_search_primary_distinct_from_build_graph` (negative control —
  fails on the pre-change template) + `test_btn_primary_uses_accent_token_and_44px_minimum`.

### Fixed
- **Citation-graph service status now explains what is limited and what to do
  (TODO 150-152, hub live audit 2026-09-14).** The sidebar showed
  "Service limited / Unknown" with no explanation or next step. `/api/graph/
  health` now returns a user-facing `{status, error, detail, fix}` for every
  limited state: the not-configured 503, the unreachable 503 (previously leaked
  the raw exception string), and the **degraded** state (endpoint up but the
  canary probe returned no data — previously fell through to a bare
  "Service limited / Unknown" because the client never handled it). The label
  names the capability ("Citation Graph: …") so the user knows what is
  affected.
- **The internal crossref-local endpoint URL is no longer shown to users.**
  The Advanced panel printed the raw `{{ api_url }}` (e.g.
  `http://127.0.0.1:8000`) and the health endpoint body carried `api_url`;
  both are removed. The UI keeps the Configured / Not-configured state label.

### Added
- **i18n: English default + full Japanese translation (TODO 152, operator
  directive 2026-09-14).** Django gettext for the server templates (all 50
  user-facing strings in `scholar.html` wrapped), `LocaleMiddleware` +
  `LANGUAGES` in settings, and a Japanese catalog
  (`src/scitex_scholar/locale/ja/LC_MESSAGES/django.po` + compiled `.mo`, 67
  msgids — proper nouns like DOI/CrossRef API/format names stay in Latin).
  Mounted in the hub the page follows Django's active language
  (`django_language` cookie); standalone follows the browser locale.
  Client-rendered strings use a server-rendered per-language JSON dict
  (`<script id="SCHOLAR_I18N">` + `scholarT()` in `stx-mount.js`) — an interim
  mechanism, to be replaced by scitex-ui's shared shell-i18n primitive
  (`scitex-ui-shell-i18n-en-ja-20260914`) when it publishes.
  Guards: 4 tests (EN default render; JA render not byte-identical to EN; JA
  render has no untranslated labels; catalog translates every msgid).
  147 `_django` pass (143 + 4); audit 0 unmasked.

### Fixed
- **JA translations now load when mounted in the hub.** The catalog was at
  `src/scitex_scholar/locale/` (one level above the app path); Django only
  discovers `<app path>/locale`, and the hub installs `ScholarEditorConfig`
  (app path `src/scitex_scholar/_django`) without knowing scholar's source
  tree — so `gettext("Search databases")` stayed English on the mount while
  standalone (which had a `LOCALE_PATHS` override) worked. The catalog is now
  at `src/scitex_scholar/_django/locale/ja/LC_MESSAGES/` (Django's default app
  discovery) and the `LOCALE_PATHS` override is removed, so both mounts use the
  same mechanism. The compiled `.mo` is force-tracked at the new path.
  Guard: `test_ja_compiled_mo_exists_at_app_locale_path`.

### Fixed
- **JA translations for the three `{% blocktrans %}` sentences** (search
  description, query-syntax help, library description). Django's blocktrans
  msgid is the RAW block text (newlines + indentation, tags kept); the earlier
  catalog generator collapsed whitespace, so those msgids mismatched the
  runtime gettext lookup and the sentences silently rendered English in JA —
  a mixed-language page that violated the operator's no-mix contract and left
  a stray `>Export<` (hub-measured). The generator now keys the catalog on the
  exact raw msgids (verified by instrumenting gettext on a live render) and
  escapes newlines correctly for `.po`. Verified: all three sentences render in
  Japanese, no English label leaks into the JA render, JA ≠ EN.
