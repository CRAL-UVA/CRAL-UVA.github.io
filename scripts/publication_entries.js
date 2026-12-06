#!/usr/bin/env node
/*
 * Prints, as JSON, the papers the publications page shows, and the name each
 * one's thumbnail goes by. It runs the page's own parsing, filtering, and
 * deduplication from js/publications.js, so the thumbnail builder makes
 * images for exactly those papers and names them the way the page looks
 * them up.
 *
 *   node scripts/publication_entries.js | python3 scripts/publication_thumbnails.py
 */
"use strict";

var fs = require("fs");
var path = require("path");

var root = path.join(__dirname, "..");
var pubs = require(path.join(root, "js", "publications.js"));
var bib = fs.readFileSync(path.join(root, "documents", "references.bib"), "utf8");

pubs.config.logDropped = false;

var papers = pubs.process(bib).map(function (entry) {
  return {
    name: pubs.thumbName(entry),
    title: entry.title,
    year: entry.year || "",
    arxiv: pubs.arxivId(entry),
    url: entry.url || "",
    doi: entry.doi || ""
  };
});

process.stdout.write(JSON.stringify(papers, null, 2) + "\n");
