#!/usr/bin/env node
/*
 * Herter Video torrent streaming server.
 *
 * Usage: node server.js <torrent-file | magnet-uri> <download-dir>
 *
 * Adds the torrent with WebTorrent, picks the biggest video file and serves it
 * over a local HTTP server with Range support. Prints one JSON line to stdout:
 *   {"url": "...", "name": "...", "length": 123}
 */

import fs from "fs";
import http from "http";
import path from "path";

let WebTorrent;
try {
  WebTorrent = (await import("webtorrent")).default;
} catch (err) {
  console.error("WE_TORRENT_MISSING");
  process.exit(2);
}

const VIDEO_EXT = new Set([
  ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
  ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".vob", ".ogv", ".3gp",
  ".divx", ".xvid", ".rmvb", ".rm", ".asf",
]);

const source = process.argv[2];
const downloadDir = process.argv[3] || path.join(process.cwd(), ".torrent-data");
if (!source) {
  console.error("Немає торент-файлу або magnet-посилання");
  process.exit(1);
}
fs.mkdirSync(downloadDir, { recursive: true });

let torrentSource = source;
try {
  if (fs.existsSync(source) && fs.statSync(source).isFile()) {
    torrentSource = fs.readFileSync(source);
  }
} catch (err) {
  console.error(err && err.message ? err.message : String(err));
  process.exit(1);
}

const client = new WebTorrent();

function emit(payload) {
  process.stdout.write(JSON.stringify(payload) + "\n");
}

function pickFile(torrent) {
  const videos = torrent.files.filter((file) =>
    VIDEO_EXT.has(path.extname(file.name).toLowerCase())
  );
  const list = videos.length ? videos : torrent.files;
  return list.slice().sort((a, b) => b.length - a.length)[0];
}

client.on("error", (err) => {
  console.error(err && err.message ? err.message : String(err));
  process.exit(1);
});

client.add(torrentSource, { path: downloadDir }, (torrent) => {
  const file = pickFile(torrent);
  if (!file) {
    console.error("У торенті не знайдено файлів");
    process.exit(1);
  }

  const server = http.createServer((req, res) => {
    const total = file.length;
    const range = req.headers.range;
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Accept-Ranges", "bytes");
    if (range) {
      const match = /bytes=(\d*)-(\d*)/.exec(range);
      let start = match && match[1] ? parseInt(match[1], 10) : 0;
      let end = match && match[2] ? parseInt(match[2], 10) : total - 1;
      if (isNaN(start) || start < 0) start = 0;
      if (isNaN(end) || end >= total) end = total - 1;
      if (start > end) {
        res.statusCode = 416;
        res.setHeader("Content-Range", "bytes */" + total);
        res.end();
        return;
      }
      res.statusCode = 206;
      res.setHeader("Content-Range", "bytes " + start + "-" + end + "/" + total);
      res.setHeader("Content-Length", end - start + 1);
      res.setHeader("Content-Type", "video/mp4");
      if (req.method === "HEAD") {
        res.end();
        return;
      }
      file.createReadStream({ start, end }).pipe(res);
    } else {
      res.setHeader("Content-Length", total);
      res.setHeader("Content-Type", "video/mp4");
      if (req.method === "HEAD") {
        res.end();
        return;
      }
      file.createReadStream().pipe(res);
    }
  });

  server.listen(0, "127.0.0.1", () => {
    const port = server.address().port;
    emit({
      url: "http://127.0.0.1:" + port + "/stream",
      name: torrent.name || file.name,
      length: file.length,
    });
  });

  const shutdown = () => {
    try {
      client.destroy();
    } catch (err) {
      /* ignore */
    }
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 1000);
  };
  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
});
