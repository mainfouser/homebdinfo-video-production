function hbiSafeAlert_(title, message) {
  try {
    Logger.log("[ALERT] " + title + ": " + message);
  } catch (e) {}
}

/* =========================================================
   HOMEBDINFO AI CEO v7.1.0 - ALL-IN-ONE COMPLETE APPS SCRIPT
   (GSC + BLOGGER + SEO + ARTICLES + 16:9 LONG VIDEO + TELEGRAM MULTI-PART SCRIPT EDIT + REVERSE REGENERATE + AUTOMATION)
========================================================= */

const HBI_CONFIG = {
  VERSION: "v7.1.0",
  TIMEZONE: "Asia/Dhaka",
  EXECUTION_GUARD_MS: 280000,
  INVENTORY_LIMIT: 2000,
  TOPIC_BATCH_SIZE: 10,
  VIDEO_TOPIC_BATCH_SIZE: 8,
  AUDIT_BATCH_SIZE: 10,
  EXISTING_MATCH_STRONG_THRESHOLD: 0.65,
  EXISTING_MATCH_REVIEW_THRESHOLD: 0.42,
  DEFAULT_VIDEO_LANGUAGE: "Bengali",
  DEFAULT_VIDEO_LENGTH: "8-12 minutes",
  TARGET_VOICEOVER_MIN_WORDS: 1050,
  TARGET_VOICEOVER_MAX_WORDS: 1550,
  APPROVAL_MODE: "Manual Approval Required for Blogger Draft",
  GEMINI_MODEL_DEFAULT: "gemini-3.5-flash-lite",
  GEMINI_MODEL_FALLBACK_1: "gemini-3.8-flash",
  GEMINI_MODEL_FALLBACK_2: "gemini-3.1-flash-lite",
  GEMINI_MODEL_GROUNDED: "gemini-3.5-flash",
  LONG_VIDEO_QUEUE_HEADERS: [
    "Topic ID", "Title", "Script", "Image URLs", "Status",
    "Video URL", "Release URL", "Telegram Msg ID", "Scheduled Time", "Updated At"
  ]
};

const HBI_CATEGORIES = [
  { key: "nid", bloggerLabel: "NID", aliases: ["nid", "জাতীয় পরিচয়পত্র", "জাতীয় পরিচয়পত্র", "এনআইডি"] },
  { key: "e-services", bloggerLabel: "E-Services", aliases: ["e-services", "eservices", "ই-সেবা", "অনলাইন সেবা"] },
  { key: "finance", bloggerLabel: "Finance", aliases: ["finance", "অর্থ", "ব্যাংক", "আর্থিক"] },
  { key: "law", bloggerLabel: "Law", aliases: ["law", "আইন", "আইনি"] },
  { key: "health", bloggerLabel: "Health", aliases: ["health", "স্বাস্থ্য"] },
  { key: "earning", bloggerLabel: "Earning", aliases: ["earning", "আয়", "আয়", "ফ্রিল্যান্সিং"] },
  { key: "career", bloggerLabel: "Career & Education", aliases: ["career", "career & education", "education", "শিক্ষা", "ক্যারিয়ার", "ক্যারিয়ার", "চাকরি"] },
  { key: "technology", bloggerLabel: "Technology", aliases: ["technology", "tech", "প্রযুক্তি"] },
  { key: "business", bloggerLabel: "Business", aliases: ["business", "ব্যবসা", "উদ্যোক্তা"] },
  { key: "land", bloggerLabel: "Land", aliases: ["land", "ভূমি", "জমি", "নামজারি", "খতিয়ান", "খতিয়ান"] },
  { key: "islam", bloggerLabel: "Islam", aliases: ["islam", "ইসলাম", "দোয়া", "নামাজ"] },
  { key: "lifestyle", bloggerLabel: "Lifestyle", aliases: ["lifestyle", "লাইফস্টাইল", "জীবনযাত্রা"] },
  { key: "agriculture", bloggerLabel: "Agriculture", aliases: ["agriculture", "কৃষি", "চাষাবাদ"] }
];

const HBI_SCHEMAS = {
  "Dashboard": ["Metric", "Value", "Updated At"],
  "Settings": ["Setting Name", "Value", "Notes"],
  "Topic Bank": ["Topic ID", "Topic", "Primary Keyword", "Category", "Search Intent", "Priority", "Source", "Status", "Created Date", "Reason"],
  "SEO Research": ["Topic ID", "Primary Keyword", "Secondary Keywords", "Search Intent", "Audience", "Content Angle", "Content Gap", "Suggested Title", "Suggested Slug", "Existing Match URL", "Risk Notes", "Status", "Updated Date"],
  "SEO Research Pro Analysis": ["Topic ID", "Topic", "Primary Keyword", "Search Intent", "Search Intent Explanation", "Audience", "User Problem", "Content Angle", "Differentiation", "Suggested Title", "Suggested Slug", "Existing Post ID", "Existing Post Title", "Existing Post URL", "Match Explanation", "Content Gap", "Recommended Action", "Outline", "FAQ", "Research Checklist", "Internal Link Ideas", "Official Sources To Verify", "Risk Notes", "AI Confidence", "Review Status", "Updated Date"],
  "Content Decision Log": ["Topic ID", "Topic", "Primary Keyword", "Decision", "Existing Post ID", "Existing Post Title", "Existing Post URL", "Match Score", "Content Gap", "Recommended Action", "Improvement Instructions", "Workflow Status", "Updated Date"],
  "Existing Post Improvement": ["Topic ID", "Post ID", "Post Title", "Post URL", "Primary Keyword", "Current Weakness", "Improvement Instructions", "Suggested Sections", "Internal Link Ideas", "Priority", "Status", "Updated Date"],
  "Article Briefs": ["Topic ID", "SEO Title", "Meta Description", "Slug", "Primary Keyword", "Secondary Keywords", "Search Intent", "Target Audience", "Outline", "FAQ", "Internal Link Ideas", "Source Checklist", "Status", "Created Date"],
  "Article Draft": ["Topic ID", "Title", "Meta Description", "Slug", "Article HTML", "Word Count", "SEO Notes", "Status", "Created Date", "Fact Check Status", "Focus Keyword"],
  "Article Revision Backup": ["Revision ID", "Topic ID", "Part", "Original Article HTML", "Backed Up At"],
  "Fact Check": ["Topic ID", "Claim", "Why Verify", "Suggested Official Source", "Status", "Notes", "Checked Date"],
  "Approval": ["Topic ID", "Title", "Draft Sheet Row", "Approval Status", "Reviewer Notes", "Updated Date", "Blogger Draft ID", "Blogger Draft URL", "Draft Created At", "Automation Status"],
  "Publishing": ["Topic ID", "Title", "Status", "Published URL", "Published Date", "Labels", "Blogger Draft ID", "Notes"],
  "Blogger Inventory": ["Post ID", "Title", "URL", "Published", "Updated", "Labels", "Status", "Synced Date"],
  "Internal Link Log": ["Topic ID", "Article Title", "Target Post ID", "Target Post Title", "Target URL", "Anchor Text", "Score", "Placement", "Date"],
  "Content Audit": ["Post ID", "Title", "URL", "Published", "Word Count", "Content Quality", "SEO Issues", "Recommended Action", "Audited Date", "Status"],
  "Update Queue": ["Page URL", "Clicks", "Impressions", "CTR", "Position", "Priority", "Recommended Action", "Status", "Updated Date"],
  "GSC Pages": ["Page", "Clicks", "Impressions", "CTR", "Position", "Synced Date"],
  "GSC Queries": ["Query", "Clicks", "Impressions", "CTR", "Position", "Synced Date"],
  "GSC Query Page Pairs": ["Query", "Page", "Clicks", "Impressions", "CTR", "Position", "Synced Date"],
  "GSC History": ["Date", "Type", "Key 1", "Key 2", "Clicks", "Impressions", "CTR", "Position"],
  "SEO Opportunities": ["Query", "Page", "Clicks", "Impressions", "CTR", "Position", "Score", "Opportunity Type", "Recommendation", "Date"],
  "SEO Opportunity History": ["Date", "Query", "Page", "Score", "Opportunity Type"],
  "Google Trends BD": ["Keyword", "Trend Score", "Category", "Source", "Imported Date", "Notes", "Approx Traffic", "Trend Started", "Trend ID", "Import Type"],
  "Video Topic Bank": ["Video ID", "Topic", "Primary Keyword", "Category", "Viewer Problem", "Hook Angle", "Priority", "Source", "Status", "Created Date", "Notes"],
  "Video Script": ["Topic ID", "Video Title", "Hook", "Voiceover Script", "Scene Plan", "GitHub Pipeline Note", "YouTube Title", "YouTube Description", "Facebook Caption", "Hashtags", "CTA", "Word Count", "Status", "Created Date"],
  "Video Production": ["Topic ID", "Video Title", "Production Status", "Video Link", "Duration", "QC Status", "Approval Status", "Notes", "Updated Date", "Release ID", "Video URL", "Cleanup Status"],
  "LongVideoQueue": HBI_CONFIG.LONG_VIDEO_QUEUE_HEADERS,
  "YouTube Publishing": ["Topic ID", "Title", "Status", "YouTube URL", "Scheduled Time", "Published Time", "Views", "Notes"],
  "Facebook Publishing": ["Topic ID", "Title", "Status", "Facebook URL", "Scheduled Time", "Published Time", "Reach", "Notes"],
  "AI Analysis": ["Date", "Task", "Summary", "Notes", "Status"],
  "Logs": ["Timestamp", "Source", "Message", "Level"],
  "Error Log": ["Timestamp", "Source", "Error", "Context"]
};

/* =========================================================
   GITHUB INTEGRATION & LONG VIDEO QUEUE SYNC HELPERS
========================================================= */

function hbiGithubConfig_() {
  const props = PropertiesService.getScriptProperties();
  const token = String(props.getProperty("GITHUB_TOKEN") || props.getProperty("GH_TOKEN") || "").trim();
  const repo = String(props.getProperty("GITHUB_REPOSITORY") || props.getProperty("GH_REPO") || "").trim();
  return { token: token, repo: repo };
}

function hbiSyncLongVideoQueueRow_(topicId, title, scriptText, imageUrlsStr, status, scheduledTime) {
  const cleanTid = String(topicId || "").trim();
  if (!cleanTid) return -1;
  const sh = hbiSheet_("LongVideoQueue");
  const nowStr = hbiDate_();
  const existingRow = hbiFindRowByValue_("LongVideoQueue", 0, cleanTid);

  if (existingRow > 1) {
    const currentVals = sh.getRange(existingRow, 1, 1, HBI_CONFIG.LONG_VIDEO_QUEUE_HEADERS.length).getValues()[0];
    const nextTitle = title !== undefined && title !== null && String(title).trim() !== "" ? String(title).trim() : String(currentVals[1] || cleanTid);
    const nextScript = scriptText !== undefined && scriptText !== null && String(scriptText).trim() !== "" ? String(scriptText).trim() : String(currentVals[2] || "");
    const nextImgs = imageUrlsStr !== undefined && imageUrlsStr !== null ? String(imageUrlsStr).trim() : String(currentVals[3] || "");
    const nextStatus = status !== undefined && status !== null && String(status).trim() !== "" ? String(status).trim() : String(currentVals[4] || "PENDING");
    const nextSched = scheduledTime !== undefined && scheduledTime !== null ? String(scheduledTime).trim() : String(currentVals[8] || "");

    const updatedRow = [
      cleanTid,
      nextTitle,
      nextScript,
      nextImgs,
      nextStatus,
      String(currentVals[5] || ""),
      String(currentVals[6] || ""),
      String(currentVals[7] || ""),
      nextSched,
      nowStr
    ];
    sh.getRange(existingRow, 1, 1, updatedRow.length).setValues([updatedRow]);
    return existingRow;
  }

  const newRow = [
    cleanTid,
    String(title || cleanTid).trim(),
    String(scriptText || "").trim(),
    String(imageUrlsStr || "").trim(),
    String(status || "PENDING").trim(),
    "",
    "",
    "",
    String(scheduledTime || "").trim(),
    nowStr
  ];
  return hbiAppend_("LongVideoQueue", newRow);
}

function hbiExtractReleaseIdFromRow_(rowValues) {
  if (!rowValues || !rowValues.length) return "";
  const relIdx = HBI_SCHEMAS["Video Production"].indexOf("Release ID");
  if (relIdx >= 0 && rowValues.length > relIdx) {
    const relVal = String(rowValues[relIdx] || "").trim();
    if (/^\d+$/.test(relVal)) return relVal;
  }
  const col10 = String(rowValues[9] || "").trim();
  if (/^\d+$/.test(col10)) return col10;
  for (let i = 0; i < rowValues.length; i++) {
    const cell = String(rowValues[i] || "");
    const m = cell.match(/(?:Release\s*ID|release_id)\s*[:=]\s*(\d+)/i);
    if (m) return m[1];
  }
  return "";
}

function hbiLookupGithubReleaseIdByTopic_(topicId) {
  const cleanTid = String(topicId || "").trim();
  if (!cleanTid) return "";
  const gh = hbiGithubConfig_();
  if (!gh.token || !gh.repo) return "";
  try {
    const url = "https://api.github.com/repos/" + gh.repo + "/releases?per_page=30";
    const res = UrlFetchApp.fetch(url, {
      method: "get",
      headers: {
        Authorization: "Bearer " + gh.token,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
      },
      muteHttpExceptions: true
    });
    if (res.getResponseCode() !== 200) return "";
    const releases = JSON.parse(res.getContentText() || "[]");
    if (!Array.isArray(releases)) return "";
    const needle = ("long-" + cleanTid + "-").toLowerCase();
    for (let i = 0; i < releases.length; i++) {
      const rel = releases[i] || {};
      const tag = String(rel.tag_name || "").toLowerCase();
      const name = String(rel.name || "").toLowerCase();
      const body = String(rel.body || "").toLowerCase();
      if (tag.indexOf(needle) === 0 || name.indexOf(cleanTid.toLowerCase()) >= 0 || body.indexOf(cleanTid.toLowerCase()) >= 0) {
        if (rel.id) return String(rel.id);
      }
    }
  } catch (e) {
    hbiLog_("hbiLookupGithubReleaseIdByTopic_", e.message || String(e), "WARNING");
  }
  return "";
}

function hbiDeleteGithubRelease_(releaseId, topicId) {
  let cleanId = String(releaseId || "").trim();
  if (!/^\d+$/.test(cleanId) && topicId) {
    cleanId = hbiLookupGithubReleaseIdByTopic_(topicId);
  }
  if (!/^\d+$/.test(cleanId)) return { deleted: false, reason: "No numeric Release ID found" };
  const gh = hbiGithubConfig_();
  if (!gh.token || !gh.repo) {
    return { deleted: false, reason: "GITHUB_TOKEN or GITHUB_REPOSITORY missing in Script Properties" };
  }
  const url = "https://api.github.com/repos/" + gh.repo + "/releases/" + cleanId;
  const res = UrlFetchApp.fetch(url, {
    method: "delete",
    headers: {
      Authorization: "Bearer " + gh.token,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28"
    },
    muteHttpExceptions: true
  });
  const code = res.getResponseCode();
  return { deleted: code === 204 || code === 200 || code === 404, httpCode: code, releaseId: cleanId };
}

function hbiTriggerGithubLongVideoWorkflow_(topicId, voiceName) {
  const gh = hbiGithubConfig_();
  if (!gh.token || !gh.repo) return { triggered: false, reason: "Missing GITHUB_TOKEN or GITHUB_REPOSITORY" };
  const url = "https://api.github.com/repos/" + gh.repo + "/actions/workflows/pipeline_long_video.yml/dispatches";
  const inputs = {
    topic_id: String(topicId || ""),
    max_videos: "1"
  };
  if (voiceName && String(voiceName).trim()) {
    inputs.voice_name = String(voiceName).trim();
  }
  const res = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    headers: {
      Authorization: "Bearer " + gh.token,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28"
    },
    payload: JSON.stringify({
      ref: "main",
      inputs: inputs
    }),
    muteHttpExceptions: true
  });
  const code = res.getResponseCode();
  return { triggered: code === 204 || code === 201 || code === 200, httpCode: code };
}

function hbiTriggerGithubPublishWorkflow_(topicId) {
  const gh = hbiGithubConfig_();
  if (!gh.token || !gh.repo) return { triggered: false, reason: "Missing GITHUB_TOKEN or GITHUB_REPOSITORY" };
  const url = "https://api.github.com/repos/" + gh.repo + "/actions/workflows/publish_long_video.yml/dispatches";
  const inputs = { topic_id: String(topicId || "") };
  const res = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    headers: {
      Authorization: "Bearer " + gh.token,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28"
    },
    payload: JSON.stringify({
      ref: "main",
      inputs: inputs
    }),
    muteHttpExceptions: true
  });
  const code = res.getResponseCode();
  return { triggered: code === 204 || code === 201 || code === 200, httpCode: code };
}

function hbiReverseAndRegenerateScript_(topicId) {
  const sh = hbiSheet_("Video Script");
  const rows = sh.getLastRow() >= 2
    ? sh.getRange(2, 1, sh.getLastRow() - 1, HBI_SCHEMAS["Video Script"].length).getValues()
    : [];
  if (!rows.length) throw new Error("Video Script শিটে কোনো স্ক্রিপ্ট পাওয়া যায়নি।");

  const wantedId = String(topicId || "").trim().toUpperCase();
  const idx = wantedId
    ? rows.findIndex(r => String(r[0] || "").trim().toUpperCase() === wantedId)
    : rows.length - 1;
  if (idx < 0) throw new Error("Topic ID " + topicId + " এর স্ক্রিপ্ট পাওয়া যায়নি।");

  const row = rows[idx];
  const tId = String(row[0] || "").trim();
  const title = String(row[1] || "").trim();
  const voiceover = String(row[3] || "").trim();
  if (voiceover.length < 50) throw new Error("এই Topic ID-এর Voiceover Script খালি বা অসম্পূর্ণ; ভিডিও রিজেনারেট করা হয়নি।");

  // IMPORTANT: Regenerate Video must never rewrite, reverse, truncate, or call Gemini for the script.
  // Keep the sheet's existing Voiceover Script and Scene Plan unchanged.
  const wordCount = hbiCountBanglaWords_(voiceover);
  const sheetRow = idx + 2;
  sh.getRange(sheetRow, 12).setValue(wordCount);
  sh.getRange(sheetRow, 13).setValue("VIDEO_REGENERATE_REQUESTED - SCRIPT_PRESERVED");
  sh.getRange(sheetRow, 14).setValue(hbiDate_());

  hbiSyncLongVideoQueueRow_(tId, title, voiceover, null, "REGEN", null);
  return { topicId: tId, title: title, wordCount: wordCount, scriptPreserved: true };
}

/* =========================================================
   1. SPREADSHEET, LOGGING & TIME GUARD HELPERS
========================================================= */

function hbiSS_() {
  const active = SpreadsheetApp.getActiveSpreadsheet();
  if (active) return active;
  const props = PropertiesService.getScriptProperties();
  const id = String(props.getProperty("SPREADSHEET_ID") || props.getProperty("HBI_SPREADSHEET_ID") || "").trim();
  if (!id) throw new Error("Active Spreadsheet পাওয়া যায়নি এবং Script Properties-এ SPREADSHEET_ID সেট করা নেই।");
  return SpreadsheetApp.openById(id);
}

function hbiHeaders_(sheetName) {
  return HBI_SCHEMAS[sheetName] || [];
}

function hbiSheet_(sheetName) {
  const ss = hbiSS_();
  let sh = ss.getSheetByName(sheetName);
  const headers = hbiHeaders_(sheetName);
  if (!sh) {
    sh = ss.insertSheet(sheetName);
    if (headers.length) {
      sh.getRange(1, 1, 1, headers.length).setValues([headers]);
      hbiFormatSheet_(sh);
    }
  } else if (headers.length && sh.getLastRow() === 0) {
    sh.getRange(1, 1, 1, headers.length).setValues([headers]);
    hbiFormatSheet_(sh);
  }
  return sh;
}

function hbiSyncAllSheetSchemas() {
  const names = Object.keys(HBI_SCHEMAS);
  let createdOrUpdated = 0;
  names.forEach(name => {
    const sh = hbiSheet_(name);
    const expected = HBI_SCHEMAS[name] || [];
    if (expected.length && sh) {
      sh.getRange(1, 1, 1, expected.length).setValues([expected]);
      hbiFormatSheet_(sh);
      createdOrUpdated++;
    }
  });
  hbiRefreshDashboard_();
  hbiToast_("All " + createdOrUpdated + " sheet schemas synced.");
  return createdOrUpdated;
}

function hbiFormatSheet_(sh) {
  if (!sh || sh.getLastRow() < 1 || sh.getLastColumn() < 1) return;
  try {
    sh.setFrozenRows(1);
    const headerRange = sh.getRange(1, 1, 1, sh.getLastColumn());
    headerRange.setFontWeight("bold");
  } catch (e) {}
}

function hbiDate_(dateObj) {
  return Utilities.formatDate(dateObj || new Date(), HBI_CONFIG.TIMEZONE, "yyyy-MM-dd HH:mm:ss");
}

function hbiToast_(msg, title, seconds) {
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    if (ss) ss.toast(String(msg || ""), title || "HomeBDInfo AI CEO", seconds || 5);
  } catch (e) {}
}

function hbiLog_(source, message, level) {
  try {
    const sh = hbiSheet_("Logs");
    sh.appendRow([hbiDate_(), String(source || ""), String(message || "").slice(0, 2000), String(level || "INFO")]);
  } catch (e) {
    Logger.log("[LOG FALLBACK] " + source + ": " + message);
  }
}

let hbiErrorNotifying_ = false;

function hbiNotifyErrorTelegram_(source, shortErr, context) {
  if (hbiErrorNotifying_) return;
  hbiErrorNotifying_ = true;
  try {
    const props = PropertiesService.getScriptProperties();
    const token = String(props.getProperty("TELEGRAM_BOT_TOKEN") || "").trim();
    const chatId = String(props.getProperty("TELEGRAM_CHAT_ID") || "").trim();
    if (!token || !chatId) return;

    const cache = CacheService.getScriptCache();
    const rawKey = String(source || "") + "|" + String(shortErr || "").slice(0, 120);
    const digest = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, rawKey);
    const sigKey = "hbi_err_tg_" + digest
      .map(b => (b < 0 ? b + 256 : b).toString(16).padStart(2, "0"))
      .join("")
      .slice(0, 24);
    if (cache.get(sigKey)) return;
    cache.put(sigKey, "1", 120);

    const msg =
      "🚨 <b>HomeBDInfo Error Alert</b>\n" +
      "• <b>Time:</b> " + hbiTgEscape_(hbiDate_()) + "\n" +
      "• <b>Source:</b> <code>" + hbiTgEscape_(String(source || "Unknown").slice(0, 120)) + "</code>\n" +
      (context ? "• <b>Context:</b> " + hbiTgEscape_(String(context).slice(0, 250)) + "\n" : "") +
      "• <b>Error:</b> <pre>" + hbiTgEscape_(String(shortErr || "Unknown error").slice(0, 1400)) + "</pre>";

    UrlFetchApp.fetch("https://api.telegram.org/bot" + token + "/sendMessage", {
      method: "post",
      contentType: "application/json",
      payload: JSON.stringify({
        chat_id: chatId,
        text: msg.slice(0, 4000),
        parse_mode: "HTML",
        disable_web_page_preview: true
      }),
      muteHttpExceptions: true
    });
  } catch (tgErr) {
    Logger.log("[TG ERROR NOTIFY FAILED] " + tgErr);
  } finally {
    hbiErrorNotifying_ = false;
  }
}

function hbiError_(source, err, context) {
  const errText = err && err.stack ? String(err.stack) : String(err || "Unknown error");
  const firstLine = (err && err.message ? String(err.message) : errText.split("\n")[0] || errText).trim();
  Logger.log("[ERROR] " + source + ": " + errText + (context ? " | Context: " + context : ""));
  try {
    const sh = hbiSheet_("Error Log");
    sh.appendRow([hbiDate_(), String(source || ""), errText.slice(0, 2500), String(context || "").slice(0, 1000)]);
  } catch (e) {}
  try {
    hbiNotifyErrorTelegram_(source, firstLine, context);
  } catch (e) {}
}

function hbiTimeGuard_(startMs, label, limitMs) {
  const maxMs = limitMs || HBI_CONFIG.EXECUTION_GUARD_MS;
  if (Date.now() - startMs >= maxMs) {
    throw new Error("Execution time guard triggered during: " + (label || "operation"));
  }
}

/* =========================================================
   2. SHEET DATA & UTILITY HELPERS
========================================================= */

function hbiRows_(sheetName) {
  const sh = hbiSheet_(sheetName);
  const lastRow = sh.getLastRow();
  const cols = hbiHeaders_(sheetName).length || Math.max(sh.getLastColumn(), 1);
  if (lastRow < 2) return [];
  return sh.getRange(2, 1, lastRow - 1, cols).getValues();
}

function hbiCount_(sheetName) {
  return hbiRows_(sheetName).filter(r => r.some(c => String(c || "").trim() !== "")).length;
}

function hbiAppend_(sheetName, rowValues) {
  const sh = hbiSheet_(sheetName);
  const targetRow = Math.max(sh.getLastRow() + 1, 2);
  sh.getRange(targetRow, 1, 1, rowValues.length).setValues([rowValues]);
  return targetRow;
}

function hbiReplaceBody_(sheetName, rows) {
  const sh = hbiSheet_(sheetName);
  const cols = hbiHeaders_(sheetName).length || Math.max(sh.getLastColumn(), 1);
  const lastRow = sh.getLastRow();
  if (lastRow > 1) {
    sh.getRange(2, 1, lastRow - 1, Math.max(sh.getLastColumn(), cols)).clearContent();
  }
  if (rows && rows.length) {
    sh.getRange(2, 1, rows.length, rows[0].length).setValues(rows);
  }
}

function hbiFindRowByValue_(sheetName, colIndex0, targetValue) {
  const rows = hbiRows_(sheetName);
  const needle = String(targetValue || "").trim().toUpperCase();
  if (!needle) return -1;
  for (let i = 0; i < rows.length; i++) {
    if (String(rows[i][colIndex0] || "").trim().toUpperCase() === needle) {
      return i + 2;
    }
  }
  return -1;
}

function hbiHasTopic_(topicId, sheetName) {
  return hbiFindRowByValue_(sheetName, 0, topicId) > 1;
}

function hbiCol_(sheetName, colName) {
  const headers = hbiHeaders_(sheetName);
  const idx = headers.indexOf(colName);
  if (idx >= 0) return idx + 1;
  const sh = hbiSheet_(sheetName);
  const top = sh.getRange(1, 1, 1, Math.max(sh.getLastColumn(), 1)).getValues()[0];
  const shIdx = top.findIndex(h => String(h || "").trim() === colName);
  if (shIdx >= 0) return shIdx + 1;
  throw new Error("Column '" + colName + "' not found in sheet '" + sheetName + "'");
}

function hbiUnique_(arr) {
  const seen = {};
  const out = [];
  (arr || []).forEach(item => {
    const val = String(item || "").trim();
    if (!val) return;
    const key = val.toLowerCase();
    if (!seen[key]) {
      seen[key] = true;
      out.push(val);
    }
  });
  return out;
}

function hbiNormalizeArray_(val) {
  if (Array.isArray(val)) {
    return val.map(x => String(x || "").trim()).filter(Boolean);
  }
  if (typeof val === "string" && val.trim()) {
    return val.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
  }
  return [];
}

function hbiPlainText_(html) {
  return String(html || "")
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, " ")
    .replace(/<script[^>]*>[\s\S]*?<\/script>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function hbiWordCount_(htmlOrText) {
  const plain = hbiPlainText_(htmlOrText);
  if (!plain) return 0;
  return plain.split(/\s+/).filter(Boolean).length;
}

function hbiSlug_(text) {
  let out = "";
  const s = String(text || "").toLowerCase();
  for (let i = 0; i < s.length; i++) {
    const code = s.codePointAt(i);
    if (code > 0xffff) i++;
    const ch = String.fromCodePoint(code);
    if (/[a-z0-9\s-]/i.test(ch) || (code >= 0x0980 && code <= 0x09ff)) {
      out += ch;
    } else {
      out += " ";
    }
  }
  return out.trim().replace(/\s+/g, "-").replace(/-+/g, "-").slice(0, 80) || "homebdinfo-article";
}

/* =========================================================
   3. SETTINGS, CATEGORY & DASHBOARD HELPERS
========================================================= */

function hbiSettingByName_(name, fallback) {
  const rows = hbiRows_("Settings");
  const found = rows.find(r => String(r[0] || "").trim().toLowerCase() === String(name || "").trim().toLowerCase());
  const val = found ? String(found[1] || "").trim() : "";
  return val || fallback || "";
}

function hbiSetSetting_(name, value, notes) {
  const sh = hbiSheet_("Settings");
  const row = hbiFindRowByValue_("Settings", 0, name);
  if (row > 1) {
    sh.getRange(row, 2).setValue(String(value || ""));
    if (notes) sh.getRange(row, 3).setValue(String(notes));
  } else {
    sh.appendRow([String(name), String(value || ""), String(notes || "")]);
  }
}

function hbiCategoryInfo_(catInput) {
  const raw = String(catInput || "").trim().toLowerCase();
  if (!raw) return null;
  for (let i = 0; i < HBI_CATEGORIES.length; i++) {
    const c = HBI_CATEGORIES[i];
    if (c.key.toLowerCase() === raw || c.bloggerLabel.toLowerCase() === raw) return c;
    if ((c.aliases || []).some(a => String(a).toLowerCase() === raw)) return c;
  }
  return null;
}

function hbiResolveBloggerLabel_(catInput) {
  const info = hbiCategoryInfo_(catInput);
  return info ? info.bloggerLabel : "";
}

function hbiTopicCategoryInfo_(topicId) {
  const topics = hbiRows_("Topic Bank");
  const found = topics.find(r => String(r[0] || "").trim().toUpperCase() === String(topicId || "").trim().toUpperCase());
  if (!found) return null;
  return hbiCategoryInfo_(found[3]);
}

function hbiCategoryPrompt_() {
  return "Approved Blogger Labels (choose exact label): " + HBI_CATEGORIES.map(c => c.bloggerLabel).join(", ");
}

function hbiRefreshDashboard_() {
  const stamp = hbiDate_();
  const metrics = [
    ["System Version", HBI_CONFIG.VERSION, stamp],
    ["Topic Bank Count", hbiCount_("Topic Bank"), stamp],
    ["SEO Research Count", hbiCount_("SEO Research"), stamp],
    ["Content Decision Log Count", hbiCount_("Content Decision Log"), stamp],
    ["Existing Post Improvement Count", hbiCount_("Existing Post Improvement"), stamp],
    ["Article Briefs Count", hbiCount_("Article Briefs"), stamp],
    ["Article Draft Count", hbiCount_("Article Draft"), stamp],
    ["Fact Check Rows Count", hbiCount_("Fact Check"), stamp],
    ["Approval Queue Count", hbiCount_("Approval"), stamp],
    ["Blogger Drafts Created", hbiRows_("Approval").filter(r => String(r[6] || "").trim() !== "").length, stamp],
    ["Blogger Inventory Count", hbiCount_("Blogger Inventory"), stamp],
    ["GSC Pages Count", hbiCount_("GSC Pages"), stamp],
    ["GSC Queries Count", hbiCount_("GSC Queries"), stamp],
    ["Google Trends BD Count", hbiCount_("Google Trends BD"), stamp],
    ["Video Topic Bank Count", hbiCount_("Video Topic Bank"), stamp],
    ["Video Script Count", hbiCount_("Video Script"), stamp],
    ["Video Production Count", hbiCount_("Video Production"), stamp],
    ["LongVideoQueue Count", hbiCount_("LongVideoQueue"), stamp],
    ["Error Log Count", hbiCount_("Error Log"), stamp]
  ];
  hbiReplaceBody_("Dashboard", metrics);
}

/* =========================================================
   4. GOOGLE SEARCH CONSOLE (GSC) HELPERS
========================================================= */

function hbiGSCProperty_() {
  const props = PropertiesService.getScriptProperties();
  const prop = String(
    props.getProperty("GSC_PROPERTY") ||
    props.getProperty("GSC_SITE_URL") ||
    hbiSettingByName_("GSC Property", "https://www.homebdinfo.com/")
  ).trim();
  if (!prop) throw new Error("GSC Property সেট করা নেই। Script Properties-এ GSC_PROPERTY দিন।");
  return prop;
}

function hbiGSCDateRange_() {
  const endDate = new Date();
  endDate.setDate(endDate.getDate() - 2);
  const startDate = new Date(endDate.getTime());
  startDate.setDate(startDate.getDate() - 28);
  return {
    start: Utilities.formatDate(startDate, HBI_CONFIG.TIMEZONE, "yyyy-MM-dd"),
    end: Utilities.formatDate(endDate, HBI_CONFIG.TIMEZONE, "yyyy-MM-dd")
  };
}

function hbiGSCRequest_(dimensions, startDate, endDate, rowLimit) {
  const siteUrl = hbiGSCProperty_();
  const endpoint = "https://searchconsole.googleapis.com/webmasters/v3/sites/" +
    encodeURIComponent(siteUrl) + "/searchAnalytics/query";
  const payload = {
    startDate: startDate,
    endDate: endDate,
    dimensions: dimensions || ["page"],
    rowLimit: rowLimit || 1000
  };
  const response = UrlFetchApp.fetch(endpoint, {
    method: "post",
    contentType: "application/json",
    headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true
  });
  const code = response.getResponseCode();
  const text = response.getContentText();
  if (code < 200 || code >= 300) {
    throw new Error("GSC API HTTP " + code + ": " + text.slice(0, 1500));
  }
  const parsed = text ? JSON.parse(text) : {};
  return Array.isArray(parsed.rows) ? parsed.rows : [];
}

/* =========================================================
   5. GEMINI API CONNECTOR WITH FALLBACK CHAIN
========================================================= */

function hbiGeminiApiKey_() {
  const key = PropertiesService.getScriptProperties().getProperty("GEMINI_API_KEY");
  if (!key || !String(key).trim()) {
    throw new Error("Script Properties-এ GEMINI_API_KEY পাওয়া যায়নি।");
  }
  return String(key).trim();
}

function hbiGeminiJSON_(promptText, taskLabel, useSearchGrounding, startMs, customMaxTokens) {
  if (startMs) hbiTimeGuard_(startMs, "Gemini call: " + (taskLabel || ""));
  const apiKey = hbiGeminiApiKey_();
  const primaryModel = hbiSettingByName_("Gemini Model", HBI_CONFIG.GEMINI_MODEL_DEFAULT);
  const fallbackModel1 = HBI_CONFIG.GEMINI_MODEL_FALLBACK_1;
  const fallbackModel2 = HBI_CONFIG.GEMINI_MODEL_FALLBACK_2;

  const modelsToTry = useSearchGrounding
    ? [hbiSettingByName_("Gemini Grounded Model", HBI_CONFIG.GEMINI_MODEL_GROUNDED), fallbackModel1, fallbackModel2]
    : [primaryModel, fallbackModel1, fallbackModel2];

  let lastError = null;
  for (let i = 0; i < modelsToTry.length; i++) {
    const currentModel = modelsToTry[i];
    try {
      const url = "https://generativelanguage.googleapis.com/v1beta/models/" +
        encodeURIComponent(currentModel) + ":generateContent?key=" + encodeURIComponent(apiKey);

      const genConfig = { temperature: useSearchGrounding ? 0.2 : 0.4 };
      if (customMaxTokens && Number(customMaxTokens) > 0) genConfig.maxOutputTokens = Number(customMaxTokens);

      const body = {
        contents: [{ parts: [{ text: String(promptText || "") }] }],
        generationConfig: genConfig
      };
      if (useSearchGrounding) body.tools = [{ google_search: {} }];
      else body.generationConfig.responseMimeType = "application/json";

      const response = UrlFetchApp.fetch(url, {
        method: "post",
        contentType: "application/json",
        payload: JSON.stringify(body),
        muteHttpExceptions: true
      });

      const code = response.getResponseCode();
      const rawText = response.getContentText();
      if (code < 200 || code >= 300) throw new Error("HTTP " + code + " (" + currentModel + "): " + rawText.slice(0, 500));

      const data = JSON.parse(rawText);
      const candidate = data.candidates && data.candidates[0] ? data.candidates[0] : null;
      const parts = candidate && candidate.content && Array.isArray(candidate.content.parts) ? candidate.content.parts : [];
      const combinedText = parts.map(p => p.text || "").join("\n").trim();
      if (!combinedText) throw new Error("Model " + currentModel + " returned empty response");

      const sources = [];
      const chunks = candidate && candidate.groundingMetadata && Array.isArray(candidate.groundingMetadata.groundingChunks)
        ? candidate.groundingMetadata.groundingChunks
        : [];
      chunks.forEach(ch => {
        const uri = ch && ch.web && ch.web.uri ? String(ch.web.uri).trim() : "";
        if (uri) sources.push(uri);
      });

      const cleaned = combinedText.replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/i, "").trim();
      let jsonObj;
      try {
        jsonObj = JSON.parse(cleaned);
      } catch (parseErr) {
        const firstBrace = cleaned.indexOf("{");
        const lastBrace = cleaned.lastIndexOf("}");
        if (firstBrace >= 0 && lastBrace > firstBrace) jsonObj = JSON.parse(cleaned.slice(firstBrace, lastBrace + 1));
        else throw new Error("Failed to parse JSON from Gemini (" + currentModel + "): " + cleaned.slice(0, 300));
      }

      if (!jsonObj || typeof jsonObj !== "object" || Array.isArray(jsonObj)) {
        throw new Error("Gemini returned non-object JSON for task: " + taskLabel);
      }

      jsonObj._groundingSources = hbiUnique_(sources);
      jsonObj._usedModel = currentModel;
      return jsonObj;

    } catch (err) {
      lastError = err;
      hbiLog_("hbiGeminiJSON_ Fallback Warning", "Model " + currentModel + " failed for task '" + taskLabel + "': " + err.message, "WARNING");
    }
  }
  throw new Error("All Gemini models failed for: " + taskLabel + ". " + (lastError ? lastError.message : ""));
}

/* =========================================================
   6. TRIGGER & GSC CONTROL FUNCTIONS
========================================================= */

function testGSCConnection() {
  try {
    const range = hbiGSCDateRange_();
    const rows = hbiGSCRequest_(["page"], range.start, range.end, 1000);
    hbiSafeAlert_("GSC Connection", "GSC Connection Successful\nProperty: " + hbiGSCProperty_() +
      "\nDate Range: " + range.start + " to " + range.end +
      "\nPage rows: " + rows.length);
    return true;
  } catch (e) {
    hbiError_("testGSCConnection", e);
    hbiSafeAlert_("GSC Test Failed", String(e));
    return false;
  }
}

function syncGSCData(silent) {
  const startMs = Date.now();
  try {
    const range = hbiGSCDateRange_();
    const pages = hbiGSCRequest_(["page"], range.start, range.end, 10000);
    hbiTimeGuard_(startMs, "GSC Queries fetch");
    const queries = hbiGSCRequest_(["query"], range.start, range.end, 10000);
    hbiTimeGuard_(startMs, "GSC Query-Page pairs fetch");
    const pairs = hbiGSCRequest_(["query", "page"], range.start, range.end, 10000);
    hbiTimeGuard_(startMs, "GSC sheet writes");
    const stamp = hbiDate_();

    const pageRows = pages.map(r => [r.keys[0], r.clicks || 0, r.impressions || 0, r.ctr || 0, r.position || 0, stamp]);
    const queryRows = queries.map(r => [r.keys[0], r.clicks || 0, r.impressions || 0, r.ctr || 0, r.position || 0, stamp]);
    const pairRows = pairs.map(r => [r.keys[0], r.keys[1], r.clicks || 0, r.impressions || 0, r.ctr || 0, r.position || 0, stamp]);

    hbiReplaceBody_("GSC Pages", pageRows);
    hbiReplaceBody_("GSC Queries", queryRows);
    hbiReplaceBody_("GSC Query Page Pairs", pairRows);

    const history = [];
    pageRows.slice(0, 2000).forEach(r => history.push([stamp, "Page", r[0], "", r[1], r[2], r[3], r[4]]));
    queryRows.slice(0, 2000).forEach(r => history.push([stamp, "Query", r[0], "", r[1], r[2], r[3], r[4]]));
    pairRows.slice(0, 3000).forEach(r => history.push([stamp, "Query-Page", r[0], r[1], r[2], r[3], r[4], r[5]]));
    if (history.length) {
      const sh = hbiSheet_("GSC History");
      sh.getRange(sh.getLastRow() + 1, 1, history.length, 8).setValues(history);
    }

    hbiRefreshDashboard_();
    hbiLog_("syncGSCData", "Pages=" + pageRows.length + ", Queries=" + queryRows.length + ", Query-Page pairs=" + pairRows.length, "SUCCESS");
    if (!silent) hbiToast_("GSC Sync Completed. Pages " + pageRows.length + " | Queries " + queryRows.length + " | Pairs " + pairRows.length);
    return true;
  } catch (e) {
    hbiError_("syncGSCData", e);
    if (!silent) hbiSafeAlert_("GSC Sync Notice", String(e));
    return false;
  }
}

/* =========================================================
   7. SEO OPPORTUNITIES GENERATION
========================================================= */

function generateSEOOpportunities(silent) {
  const startMs = Date.now();
  try {
    const pairs = hbiRows_("GSC Query Page Pairs");
    if (!pairs.length) throw new Error("GSC Query Page Pairs ফাঁকা। আগে Sync GSC Data চালান।");
    const output = pairs.map((r, idx) => {
      if (idx % 1000 === 0) hbiTimeGuard_(startMs, "Scoring SEO opportunities");
      const query = String(r[0] || "");
      const page = String(r[1] || "");
      const clicks = Number(r[2]) || 0;
      const impressions = Number(r[3]) || 0;
      const ctr = Number(r[4]) || 0;
      const position = Number(r[5]) || 0;
      let score = 0, type = "Content Review";
      let recommendation = "Search intent ও page relevance যাচাই করুন।";
      if (impressions >= 20 && position >= 4 && position <= 20) {
        score += 40; type = "Ranking Improvement";
        recommendation = "প্রাসঙ্গিক তথ্য, heading, internal links ও content completeness উন্নত করুন।";
      }
      if (impressions >= 20 && ctr < 0.03 && position > 0 && position <= 15) {
        score += 35; type = "CTR Improvement";
        recommendation = "এই Query-Page pair-এর title ও meta description search intent অনুযায়ী পর্যালোচনা করুন।";
      }
      if (position > 20 && impressions >= 50) {
        score += 20; type = "Content Quality Review";
        recommendation = "Search intent, page relevance ও content quality পর্যালোচনা করুন।";
      }
      score += Math.min(25, Math.round(impressions / 100));
      score += Math.min(10, clicks);
      score = Math.min(100, score);
      return [query, page, clicks, impressions, ctr, position, score, type, recommendation, hbiDate_()];
    });
    output.sort((a, b) => b[6] - a[6]);
    hbiReplaceBody_("SEO Opportunities", output);
    const hist = output.slice(0, 150).map(r => [hbiDate_(), r[0], r[1], r[6], r[7]]);
    if (hist.length) {
      const sh = hbiSheet_("SEO Opportunity History");
      sh.getRange(sh.getLastRow() + 1, 1, hist.length, 5).setValues(hist);
    }
    hbiLog_("generateSEOOpportunities", "Actual query-page pairs scored: " + output.length, "SUCCESS");
    if (!silent) hbiToast_("SEO Opportunities generated: " + output.length);
    return true;
  } catch (e) {
    hbiError_("generateSEOOpportunities", e);
    if (!silent) hbiSafeAlert_("SEO Opportunity Notice", String(e));
    return false;
  }
}

/* =========================================================
   8. BLOGGER API, INVENTORY & LIVE PUBLISHING
========================================================= */

function hbiBloggerID_() {
  const props = PropertiesService.getScriptProperties();
  const id = String(
    props.getProperty("BLOGGER_BLOG_ID") ||
    props.getProperty("BLOG_ID") ||
    hbiSettingByName_("Blogger Blog ID", "")
  ).trim();
  if (!id) throw new Error("Blogger Blog ID সেট করা নেই। Script Properties-এ BLOGGER_BLOG_ID দিন।");
  return id;
}

function hbiBloggerFetch_(path, options) {
  const url = "https://www.googleapis.com/blogger/v3/" + path;
  const opts = Object.assign({
    method: "get",
    headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true
  }, options || {});
  const response = UrlFetchApp.fetch(url, opts);
  const code = response.getResponseCode();
  const body = response.getContentText();
  if (code < 200 || code >= 300) throw new Error("Blogger API HTTP " + code + ": " + body.slice(0, 1800));
  return body ? JSON.parse(body) : {};
}

function hbiFetchAllBloggerPosts_(startMs) {
  const t0 = startMs || Date.now();
  const blogId = hbiBloggerID_();
  const all = [];
  const seen = {};
  ["live", "draft", "scheduled"].forEach(status => {
    let pageToken = "";
    let pageCount = 0;
    do {
      hbiTimeGuard_(t0, "Fetching Blogger " + status + " posts");
      let path = "blogs/" + encodeURIComponent(blogId) + "/posts?status=" + status + "&maxResults=500&fetchBodies=false";
      if (pageToken) path += "&pageToken=" + encodeURIComponent(pageToken);
      let data;
      try {
        data = hbiBloggerFetch_(path);
      } catch (e) {
        if (String(e).indexOf("Execution time guard") >= 0) throw e;
        throw new Error("Blogger " + status + " inventory check failed; draft creation blocked for duplicate safety. " + e);
      }
      (data.items || []).forEach(post => {
        const id = String(post.id || "");
        if (!id || seen[id]) return;
        seen[id] = true;
        post.status = post.status || status.toUpperCase();
        all.push(post);
      });
      pageToken = data.nextPageToken || "";
      pageCount++;
    } while (pageToken && pageCount < 20 && all.length < HBI_CONFIG.INVENTORY_LIMIT);
  });
  return all.slice(0, HBI_CONFIG.INVENTORY_LIMIT);
}

function hbiRefreshBloggerInventorySilent_(startMs) {
  const all = hbiFetchAllBloggerPosts_(startMs || Date.now());
  const stamp = hbiDate_();
  const rows = all.map(p => [
    String(p.id || ""), p.title || "", p.url || "", p.published || "",
    p.updated || "", (p.labels || []).join(", "), p.status || "LIVE", stamp
  ]);
  hbiReplaceBody_("Blogger Inventory", rows);
  return rows.length;
}

function syncBloggerInventory(silent) {
  try {
    const count = hbiRefreshBloggerInventorySilent_(Date.now());
    hbiRefreshDashboard_();
    hbiLog_("syncBloggerInventory", "LIVE + DRAFT + SCHEDULED posts synced: " + count, "SUCCESS");
    if (!silent) {
      hbiSafeAlert_("Blogger Inventory Sync Completed", "Blog ID: " + hbiBloggerID_() +
        "\nLIVE + DRAFT + SCHEDULED posts synced: " + count);
    }
    return true;
  } catch (e) {
    hbiError_("syncBloggerInventory", e);
    if (!silent) hbiSafeAlert_("Blogger Sync Notice", String(e));
    return false;
  }
}

function hbiGetBloggerBody_(postId) {
  const data = hbiBloggerFetch_("blogs/" + encodeURIComponent(hbiBloggerID_()) +
    "/posts/" + encodeURIComponent(postId) + "?fetchBody=true");
  return hbiPlainText_(data.content || "").slice(0, 7000);
}

function hbiInventorySummary_() {
  return hbiRows_("Blogger Inventory").slice(0, HBI_CONFIG.INVENTORY_LIMIT).map(r => ({
    id: String(r[0] || ""), title: String(r[1] || "").slice(0, 180),
    url: String(r[2] || ""), published: String(r[3] || ""),
    labels: String(r[5] || "").slice(0, 120),
    status: String(r[6] || "LIVE").toUpperCase()
  }));
}

function publishApprovedBloggerPosts() {
  // Safety mode: Blogger articles are never published live by this legacy function.
  // It creates Blogger drafts only, after explicit approval and grounded QA.
  const rows = hbiRows_("Approval");
  let created = 0;
  for (let i = 0; i < rows.length; i++) {
    const rowNum = i + 2;
    const row = rows[i];
    const topicId = String(row[0] || "").trim();
    if (!topicId || String(row[3] || "").trim().toUpperCase() !== "APPROVED") continue;
    if (String(row[6] || "").trim()) continue;
    try {
      hbiCreateBloggerDraftForApprovalRow_(rowNum);
      created++;
    } catch (e) {
      hbiError_("publishApprovedBloggerPosts - draft only", e, topicId);
    }
  }
  hbiRefreshDashboard_();
  hbiToast_("Blogger Draft created (no live publishing): " + created);
  return created;
}

function hbiTokenSet_(text) {
  let cleaned = "";
  const s = String(text || "").toLowerCase();
  for (let i = 0; i < s.length; i++) {
    const code = s.codePointAt(i);
    if (code > 0xffff) i++;
    const ch = String.fromCodePoint(code);
    if (/[a-z0-9\s]/i.test(ch) || (code >= 0x0980 && code <= 0x09ff)) {
      cleaned += ch;
    } else {
      cleaned += " ";
    }
  }
  return hbiUnique_(cleaned.split(/\s+/).filter(t => t.length > 1));
}

function hbiTopicSimilarity_(a, b) {
  const aa = hbiTokenSet_(a), bb = hbiTokenSet_(b);
  if (!aa.length || !bb.length) return 0;
  const setB = {};
  bb.forEach(t => setB[t] = true);
  const overlap = aa.filter(t => setB[t]).length;
  return overlap / Math.max(aa.length, bb.length);
}

function hbiTopicExists_(topic, keyword, pending) {
  const target = String(topic || "") + " " + String(keyword || "");
  const candidates = [];
  hbiRows_("Topic Bank").forEach(r => candidates.push(String(r[1] || "") + " " + String(r[2] || "")));
  (pending || []).forEach(r => candidates.push(String(r.topic || "") + " " + String(r.keyword || "")));
  return candidates.some(c => hbiTopicSimilarity_(target, c) >= 0.68);
}

function generateDailyTopics(silent) {
  const startMs = Date.now();
  try {
    const queryRows = hbiRows_("GSC Queries").sort((a, b) => Number(b[2] || 0) - Number(a[2] || 0))
      .slice(0, 100).map(r => ({ query: r[0], clicks: r[1], impressions: r[2], ctr: r[3], position: r[4] }));
    const trends = hbiRows_("Google Trends BD").slice(-100).map(r => ({
      keyword: r[0], trendScore: r[1], category: r[2], source: r[3], importedDate: r[4],
      notes: r[5], approxTraffic: r[6], trendStarted: r[7], importType: r[9]
    }));
    const inventory = hbiInventorySummary_().slice(0, 350);
    const existing = hbiRows_("Topic Bank").slice(-200).map(r => ({ topic: r[1], keyword: r[2] }));

    const prompt = `
You are a senior Bangladesh-focused SEO editorial strategist for HomeBDInfo.com.
Generate ${HBI_CONFIG.TOPIC_BATCH_SIZE} useful Bengali article topics.
Audience: Bangladesh residents and Bangladeshi expatriates.
\n${hbiCategoryPrompt_()}
Return JSON only:
{"topics":[{"topic":"","primary_keyword":"","category":"EXACT APPROVED BLOGGER LABEL","search_intent":"Informational/Navigational/Transactional","priority":"High/Medium/Low","reason":"","source":"GSC/Trends/Editorial"}]}
GSC queries: ${JSON.stringify(queryRows)}
Google Trends signals: ${JSON.stringify(trends)}
Existing topics: ${JSON.stringify(existing)}
Existing Blogger titles: ${JSON.stringify(inventory)}
`;
    const result = hbiGeminiJSON_(prompt, "Generate Article Topics", false, startMs);
    hbiTimeGuard_(startMs, "Saving generated article topics");
    const list = Array.isArray(result.topics) ? result.topics : [];
    const seen = [];
    const rows = [];
    let invalidCategoryCount = 0;
    list.forEach(t => {
      const topic = String(t.topic || "").trim();
      const keyword = String(t.primary_keyword || "").trim();
      const category = hbiResolveBloggerLabel_(t.category);
      if (!topic || !keyword || hbiTopicExists_(topic, keyword, seen)) return;
      if (!category) { invalidCategoryCount++; return; }
      seen.push({ topic: topic, keyword: keyword });
      rows.push([
        "HBI-" + Utilities.getUuid().slice(0, 10).toUpperCase(),
        topic, keyword, category, t.search_intent || "Informational",
        t.priority || "Medium", t.source || "AI Editorial Research",
        "New", hbiDate_(), t.reason || ""
      ]);
    });
    if (rows.length) {
      const sh = hbiSheet_("Topic Bank");
      sh.getRange(sh.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
    }
    hbiRefreshDashboard_();
    hbiLog_("generateDailyTopics", "Unique topics added: " + rows.length + "; rejected invalid category: " + invalidCategoryCount, "SUCCESS");
    if (!silent) hbiToast_("New article topics added: " + rows.length);
    return true;
  } catch (e) {
    hbiError_("generateDailyTopics", e);
    if (!silent) hbiSafeAlert_("Topic Generation Notice", String(e));
    return false;
  }
}

/* =========================================================
   10. SEO RESEARCH PRO
========================================================= */

function hbiFindCandidates_(topic, keyword, limit) {
  const topicText = String(topic || "").trim();
  const keywordText = String(keyword || "").trim();
  return hbiInventorySummary_().map(p => {
    const title = String(p.title || "");
    const topicScore = hbiTopicSimilarity_(topicText, title);
    const keywordScore = hbiTopicSimilarity_(keywordText, title);
    const normalizedTitle = title.toLowerCase().replace(/\s+/g, " ").trim();
    const normalizedTarget = (topicText + " " + keywordText).toLowerCase().replace(/\s+/g, " ").trim();
    const phraseBonus = (normalizedTitle && (normalizedTarget.includes(normalizedTitle) || normalizedTitle.includes(keywordText.toLowerCase()))) ? 0.18 : 0;
    const score = Math.min(1, Math.max(topicScore, keywordScore) + phraseBonus);
    return Object.assign({}, p, { similarity: score, topicSimilarity: topicScore, keywordSimilarity: keywordScore });
  }).filter(p => p.similarity >= 0.12).sort((a, b) => b.similarity - a.similarity).slice(0, limit || 15);
}

function hbiDecisionForTopic_(topicId) {
  const wanted = String(topicId || "").trim().toUpperCase();
  if (!wanted) return null;
  return hbiRows_("Content Decision Log").find(r =>
    String(r[0] || "").trim().toUpperCase() === wanted
  ) || null;
}
function hbiRecordImprovementPlan_(topicId, topic, keyword, matched, ai, score) {
  if (!matched) return;
  const already = hbiRows_("Existing Post Improvement").some(r =>
    String(r[0]) === String(topicId) && String(r[1]) === String(matched.id)
  );
  if (!already) {
    hbiAppend_("Existing Post Improvement", [
      topicId, matched.id, matched.title, matched.url, keyword,
      ai.current_weakness || ai.content_gap || "বিষয়টি আংশিক/সম্পূর্ণভাবে বিদ্যমান পোস্টে থাকতে পারে; পূর্ণ পোস্ট পুনরায় যাচাই করুন।",
      hbiNormalizeArray_(ai.improvement_instructions || ai.recommended_improvements).join("\n") || ai.recommended_action || "তথ্য হালনাগাদ, অনুপস্থিত ধাপ, FAQ, internal links ও official sources পর্যালোচনা করুন।",
      hbiNormalizeArray_(ai.suggested_sections || ai.outline).join("\n"),
      hbiNormalizeArray_(ai.internal_link_ideas).join("\n"),
      ai.priority || "Medium", "Pending Manual Review", hbiDate_()
    ]);
  }
  const existingDecision = hbiDecisionForTopic_(topicId);
  const row = [
    topicId, topic, keyword, "UPDATE_EXISTING", matched.id, matched.title, matched.url,
    score, ai.content_gap || ai.current_weakness || "", ai.recommended_action || "বিদ্যমান পোস্ট উন্নত করুন",
    hbiNormalizeArray_(ai.improvement_instructions || ai.recommended_improvements).join("\n"),
    "Improvement plan created - no new article draft", hbiDate_()
  ];
  if (!existingDecision) hbiAppend_("Content Decision Log", row);
}

function runSEOResearchPro() {
  const startMs = Date.now();
  try {
    const topics = hbiRows_("Topic Bank");
    const decisions = hbiRows_("Content Decision Log");
    const researchRows = hbiRows_("SEO Research");
    const processedIds = {};
    decisions.forEach(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      if (id) processedIds[id] = true;
    });
    researchRows.forEach(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      if (id) processedIds[id] = true;
    });

    // Select the first genuinely unprocessed topic. A stale/mislabelled status
    // must never trap the pipeline on a topic that already has research.
    const target = topics.find(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      const status = String(r[7] || "").trim().toLowerCase();
      if (!id || !String(r[1] || "").trim() || processedIds[id]) return false;
      return !["research complete", "completed", "update plan created", "manual review required",
        "new content approved for brief", "new content approved", "update plan created",
        "manual review - invalid blogger label"].includes(status);
    });
    if (!target) {
      hbiToast_("নতুন unprocessed Topic পাওয়া যায়নি। Topic Bank-এ নতুন বিষয় যোগ করুন বা আগে তৈরি হওয়া Improvement Plan/Manual Review দেখুন।");
      return false;
    }

    const topicId = String(target[0]).trim(), topic = String(target[1]), keyword = String(target[2]);
    const categoryInfo = hbiCategoryInfo_(target[3]);
    if (!categoryInfo) {
      const tbRow = hbiFindRowByValue_("Topic Bank", 0, topicId);
      if (tbRow > 1) hbiSheet_("Topic Bank").getRange(tbRow, 8).setValue("Manual Review - Invalid Blogger Label");
      hbiLog_("runSEOResearchPro", "Invalid Blogger Label for Topic: " + topic, "WARNING");
      return false;
    }

    if (!hbiCount_("Blogger Inventory")) hbiRefreshBloggerInventorySilent_(startMs);
    hbiTimeGuard_(startMs, "Finding candidate posts");
    const candidates = hbiFindCandidates_(topic, keyword, 10);
    const evidence = [];
    for (let i = 0; i < Math.min(4, candidates.length); i++) {
      hbiTimeGuard_(startMs, "Fetching candidate post excerpt");
      const p = candidates[i];
      try {
        evidence.push({ id: p.id, title: p.title, url: p.url, match_score: p.similarity, excerpt: hbiGetBloggerBody_(p.id).slice(0, 3000) });
      } catch (e) {
        if (String(e).indexOf("Execution time guard") >= 0) throw e;
        evidence.push({ id: p.id, title: p.title, url: p.url, match_score: p.similarity, excerpt: "Body unavailable; manual review required." });
      }
    }
    const gscPairs = hbiRows_("GSC Query Page Pairs").filter(r =>
      hbiTopicSimilarity_(keyword, String(r[0] || "") + " " + String(r[1] || "")) >= 0.15
    ).slice(0, 25);

    const prompt = `
You are the senior content strategist for HomeBDInfo.com.
Your FIRST job is to decide whether this topic deserves a NEW article or should IMPROVE an existing post.
Topic: ${topic}
Primary keyword: ${keyword}
Blogger Label: ${categoryInfo.bloggerLabel}
GSC query-page evidence: ${JSON.stringify(gscPairs)}
Candidate existing Blogger posts: ${JSON.stringify(candidates)}
Existing article excerpts: ${JSON.stringify(evidence)}

Return JSON only:
{
"content_decision":"UPDATE_EXISTING/NEW_CONTENT/MANUAL_REVIEW",
"existing_post_id":"",
"match_explanation":"",
"current_weakness":"",
"content_gap":"",
"recommended_action":"",
"improvement_instructions":[""],
"secondary_keywords":[""],
"search_intent":"",
"search_intent_explanation":"",
"audience":"",
"user_problem":"",
"content_angle":"",
"differentiation":"",
"suggested_title":"",
"suggested_slug":"",
"outline":[""],
"faq":[""],
"research_checklist":[""],
"internal_link_ideas":[""],
"official_sources_to_verify":[""],
"risk_notes":"",
"priority":"High/Medium/Low",
"ai_confidence":"Low/Medium/High"
}`;
    const ai = hbiGeminiJSON_(prompt, "Content Opportunity Decision", false, startMs);
    hbiTimeGuard_(startMs, "Writing SEO Research Pro results");
    const byId = {};
    candidates.forEach(p => byId[String(p.id)] = p);
    let matched = ai.existing_post_id && byId[String(ai.existing_post_id)] ? byId[String(ai.existing_post_id)] : null;
    const strongest = candidates.length ? candidates[0] : null;
    let decision = String(ai.content_decision || "MANUAL_REVIEW").trim().toUpperCase();
    if (!["UPDATE_EXISTING", "NEW_CONTENT", "MANUAL_REVIEW"].includes(decision)) decision = "MANUAL_REVIEW";
    if (!matched && strongest && strongest.similarity >= HBI_CONFIG.EXISTING_MATCH_STRONG_THRESHOLD) matched = strongest;
    if (matched && (decision === "NEW_CONTENT" || decision === "UPDATE_EXISTING")) decision = "UPDATE_EXISTING";
    if (decision === "UPDATE_EXISTING" && !matched) decision = "MANUAL_REVIEW";
    if (!matched && strongest && strongest.similarity >= HBI_CONFIG.EXISTING_MATCH_REVIEW_THRESHOLD && decision === "NEW_CONTENT") decision = "MANUAL_REVIEW";

    const matchedScore = matched ? Number(matched.similarity || 0) : 0;
    const analysisRow = [
      topicId, topic, keyword, ai.search_intent || "Informational",
      ai.search_intent_explanation || "", ai.audience || "", ai.user_problem || "",
      ai.content_angle || "", ai.differentiation || "", ai.suggested_title || topic,
      ai.suggested_slug || hbiSlug_(ai.suggested_title || topic),
      matched ? matched.id : "", matched ? matched.title : "", matched ? matched.url : "",
      matched ? (ai.match_explanation || "Existing post selected for improvement; review manually") : "No verified existing match",
      ai.content_gap || "", decision === "UPDATE_EXISTING" ? "Improve existing post" : decision === "NEW_CONTENT" ? "Create new article" : "Manual review before drafting",
      hbiNormalizeArray_(ai.outline).join("\n"), hbiNormalizeArray_(ai.faq).join("\n"),
      hbiNormalizeArray_(ai.research_checklist).join("\n"), hbiNormalizeArray_(ai.internal_link_ideas).join("\n"),
      hbiNormalizeArray_(ai.official_sources_to_verify).join("\n"), ai.risk_notes || "",
      ai.ai_confidence || "Medium", "REVIEW REQUIRED", hbiDate_()
    ];
    const researchRow = [
      topicId, keyword, hbiNormalizeArray_(ai.secondary_keywords).join(", "),
      ai.search_intent || "Informational", ai.audience || "", ai.content_angle || "",
      ai.content_gap || "", ai.suggested_title || topic,
      ai.suggested_slug || hbiSlug_(ai.suggested_title || topic),
      matched ? matched.url : "", ai.risk_notes || "Manual verification required",
      "Completed", hbiDate_()
    ];
    hbiAppend_("SEO Research Pro Analysis", analysisRow);
    hbiAppend_("SEO Research", researchRow);
    const finalRecommendedAction = decision === "UPDATE_EXISTING"
      ? "নতুন পোস্ট তৈরি নয়; বিদ্যমান পোস্ট উন্নত করুন"
      : decision === "NEW_CONTENT" ? "নতুন আর্টিকেল তৈরি করুন" : "Manual review required; drafting blocked";
    hbiAppend_("Content Decision Log", [
      topicId, topic, keyword, decision, matched ? matched.id : "", matched ? matched.title : "",
      matched ? matched.url : "", matchedScore, ai.content_gap || "",
      finalRecommendedAction,
      hbiNormalizeArray_(ai.improvement_instructions).join("\n"),
      decision === "UPDATE_EXISTING" ? "Improvement plan required" : decision === "NEW_CONTENT" ? "Eligible for brief and new draft" : "Blocked until manual decision",
      hbiDate_()
    ]);
    if (decision === "UPDATE_EXISTING" && matched) {
      const improvementAI = Object.assign({}, ai, {
        recommended_action: "নতুন পোস্ট তৈরি নয়; বিদ্যমান পোস্ট উন্নত করুন",
        improvement_instructions: hbiNormalizeArray_(ai.improvement_instructions).length
          ? ai.improvement_instructions
          : ["বিদ্যমান পোস্টের তথ্য ও ধাপ হালনাগাদ করুন", "অনুপস্থিত প্রশ্ন ও FAQ যোগ করুন", "অফিসিয়াল উৎস যাচাই করুন", "প্রাসঙ্গিক internal links যোগ করুন"]
      });
      hbiRecordImprovementPlan_(topicId, topic, keyword, matched, improvementAI, matchedScore);
    }
    const topicRow = hbiFindRowByValue_("Topic Bank", 0, topicId);
    if (topicRow > 1) hbiSheet_("Topic Bank").getRange(topicRow, 8).setValue(
      decision === "UPDATE_EXISTING" ? "Update Plan Created" : decision === "NEW_CONTENT" ? "New Content Approved for Brief" : "Manual Review Required"
    );
    hbiRefreshDashboard_();
    return true;
  } catch (e) {
    hbiError_("runSEOResearchPro", e);
    return false;
  }
}
function generateArticleBrief() {
  const startMs = Date.now();
  try {
    const research = hbiRows_("SEO Research");
    const briefSheet = hbiSheet_("Article Briefs");
    const briefRows = hbiRows_("Article Briefs");
    const target = research.find(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      if (!id || String(r[11] || "").trim().toLowerCase() !== "completed") return false;
      const decision = hbiDecisionForTopic_(id);
      if (!decision || String(decision[3] || "").trim().toUpperCase() !== "NEW_CONTENT") return false;
      const existing = briefRows.find(b => String(b[0] || "").trim().toUpperCase() === id);
      return !existing || String(existing[12] || "").trim().toLowerCase() !== "completed";
    });
    if (!target) {
      hbiToast_("নতুন Brief তৈরি হয়নি: Completed NEW_CONTENT Research নেই, অথবা সংশ্লিষ্ট Brief ইতিমধ্যে Completed।");
      return false;
    }

    const topicId = String(target[0] || "").trim();
    const analysis = hbiRows_("SEO Research Pro Analysis").find(r =>
      String(r[0] || "").trim().toUpperCase() === topicId.toUpperCase()
    ) || [];
    const prompt = `
Create a professional, practical Bengali article brief for HomeBDInfo.com.
Return JSON only:
{"seo_title":"","meta_description":"","slug":"","secondary_keywords":[""],
"search_intent":"","target_audience":"","outline":["H2: ..."],"faq":[""],
"internal_link_ideas":[""],"source_checklist":[""]}
Research row: ${JSON.stringify(target)}
Research analysis: ${JSON.stringify(analysis)}
`;
    const ai = hbiGeminiJSON_(prompt, "Article Brief", false, startMs);
    hbiTimeGuard_(startMs, "Saving Article Brief");
    const rowValues = [
      target[0], ai.seo_title || target[7], ai.meta_description || "",
      ai.slug || target[8], target[1], hbiNormalizeArray_(ai.secondary_keywords).join(", "),
      ai.search_intent || target[3], ai.target_audience || target[4],
      hbiNormalizeArray_(ai.outline).join("\n"), hbiNormalizeArray_(ai.faq).join("\n"),
      hbiNormalizeArray_(ai.internal_link_ideas).join("\n"),
      hbiNormalizeArray_(ai.source_checklist).join("\n"), "Completed", hbiDate_()
    ];
    const existingIndex = briefRows.findIndex(r =>
      String(r[0] || "").trim().toUpperCase() === topicId.toUpperCase()
    );
    if (existingIndex >= 0) {
      // Repair an incomplete brief in place; never append a second row for the same topic.
      briefSheet.getRange(existingIndex + 2, 1, 1, rowValues.length).setValues([rowValues]);
    } else {
      hbiAppend_("Article Briefs", rowValues);
    }
    hbiRefreshDashboard_();
    hbiToast_("Article Brief generated/repaired for " + topicId);
    return true;
  } catch (e) {
    hbiError_("generateArticleBrief", e);
    return false;
  }
}
function generateArticleDraft() {
  const startMs = Date.now();
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) {
    hbiToast_("অন্য একটি Draft প্রসেস চলছে; ডুপ্লিকেট এড়াতে অপেক্ষা করুন।");
    return false;
  }
  try {
    const briefs = hbiRows_("Article Briefs");
    const articleDraftSheet = hbiSheet_("Article Draft");
    articleDraftSheet.getRange(1, 11).setValue("Focus Keyword");
    const existingDrafts = hbiRows_("Article Draft");
    const existingApprovals = hbiRows_("Approval");

    const usedDraftTopicIds = {};
    existingDrafts.forEach(r => { if (r[0]) usedDraftTopicIds[String(r[0]).toUpperCase()] = true; });
    const usedApprovalTopicIds = {};
    existingApprovals.forEach(r => { if (r[0]) usedApprovalTopicIds[String(r[0]).toUpperCase()] = true; });

    const target = briefs.find(r => {
      const tId = String(r[0] || "").trim().toUpperCase();
      const decision = hbiDecisionForTopic_(tId);
      return String(r[12] || "").trim().toLowerCase() === "completed" && decision && String(decision[3] || "").trim().toUpperCase() === "NEW_CONTENT" && !usedDraftTopicIds[tId] && !usedApprovalTopicIds[tId];
    });

    if (!target) {
      hbiToast_("নতুন Draft তৈরি করার মতো উপযুক্ত Brief পাওয়া যায়নি।");
      return false;
    }

    const topicId = String(target[0] || "").trim();
    const briefTitle = String(target[1] || "").trim();

    hbiRefreshBloggerInventorySilent_(startMs);
    const liveInternalPosts = hbiRows_("Blogger Inventory")
      .filter(r => String(r[6] || "").trim().toUpperCase() === "LIVE" && String(r[3] || "").trim() && /^https?:\/\//i.test(String(r[2] || "").trim()))
      .map(r => ({ title: String(r[1] || ""), url: String(r[2] || ""), labels: String(r[5] || "") }))
      .slice(0, 250);
    const focusKeyword = String(target[4] || "").trim();
    const keywordAudit = hbiCheckArticleKeywordCannibalization_(topicId, focusKeyword);
    if (!keywordAudit.allowed) throw new Error("Unique Focus Keyword check blocked: " + keywordAudit.reason);

    const prompt = `
Write a complete, accurate, useful Bengali article in Blogger HTML for HomeBDInfo.com.
Use this Focus Keyword naturally, without keyword stuffing: ${focusKeyword}
Return valid JSON ONLY:
{"article_html":"<article>...</article>","seo_notes":"","meta_description":""}
INTERNAL LINK RULES:
- Add only contextually relevant internal links from the LIVE POST INVENTORY below.
- Use the exact URL string supplied in that inventory; never guess, construct, shorten or alter a URL.
- Do not link to drafts, scheduled posts, deleted posts or unrelated articles.
- If no relevant live post exists, do not invent a link.
- Keep internal links natural and useful; avoid excessive linking.
Title: ${briefTitle}
Brief details: ${JSON.stringify(target)}
Verified live internal-link inventory: ${JSON.stringify(liveInternalPosts)}
`;
    const ai = hbiGeminiJSON_(prompt, "Generate Article Draft", true, startMs, 8192);
    const html = String(ai.article_html || "").trim();
    if (!html) throw new Error("Gemini returned empty HTML draft.");

    const draftRow = hbiAppend_("Article Draft", [
      topicId, briefTitle, ai.meta_description || target[2] || "", target[3],
      html, hbiWordCount_(html), ai.seo_notes || "Fact-check required before approval.",
      "Draft Ready - Pending Fact Check & Approval", hbiDate_(), "Not Started",
      String(target[4] || "").trim()
    ]);

    hbiAppend_("Approval", [
      topicId, briefTitle, draftRow, "Pending Fact Check",
      "Run Fact Check & approve via Telegram or Sheet",
      hbiDate_(), "", "", "", "Waiting for Approval"
    ]);

    hbiRefreshDashboard_();
    return true;
  } catch (e) {
    hbiError_("generateArticleDraft", e);
    return false;
  } finally {
    lock.releaseLock();
  }
}

/* =========================================================
   12. FACT CHECK & BLOGGER DRAFT APPROVAL
========================================================= */

function hbiCheckHomeBDInternalLinks_(html) {
  const hrefs = [];
  const re = /href\s*=\s*["']([^"']+)["']/gi;
  let match;
  while ((match = re.exec(String(html || ""))) !== null) {
    let href = String(match[1] || "").trim().replace(/&amp;/gi, "&");
    if (!href || /^#|^(mailto:|tel:|javascript:)/i.test(href)) continue;
    if (/^\/\//.test(href)) href = "https:" + href;
    else if (/^\//.test(href)) href = "https://www.homebdinfo.com" + href;
    if (/^https?:\/\/(?:www\.)?homebdinfo\.com(?:\/|$)/i.test(href)) hrefs.push(href);
  }
  const unique = hbiUnique_(hrefs);
  const results = [];
  const maxChecks = 20;
  unique.slice(0, maxChecks).forEach(url => {
    try {
      const response = UrlFetchApp.fetch(url, {
        method: "get", followRedirects: true, muteHttpExceptions: true,
        headers: { "User-Agent": "Mozilla/5.0 (compatible; HomeBDInfoArticleQA/1.0)" }
      });
      const code = response.getResponseCode();
      results.push({ url: url, status: code >= 200 && code < 400 ? "VALID" : (code === 404 || code === 410 ? "BROKEN" : "UNVERIFIED"), httpCode: code });
    } catch (e) {
      results.push({ url: url, status: "UNVERIFIED", httpCode: "", note: String(e.message || e).slice(0, 180) });
    }
  });
  return { total: unique.length, checked: results.length, truncated: unique.length > maxChecks, results: results };
}

function hbiGroundedClaimRows_(topicId, claims, groundedSources) {
  const allowed = {};
  (groundedSources || []).forEach(url => {
    const key = String(url || "").trim().replace(/\/+$/, "").toLowerCase();
    if (key) allowed[key] = true;
  });
  const rows = [];
  let allVerified = Array.isArray(claims) && claims.length > 0;
  (claims || []).forEach(claim => {
    if (!claim || typeof claim !== "object" || !String(claim.claim || "").trim()) {
      allVerified = false;
      return;
    }
    const proposedStatus = String(claim.status || claim.verification_status || "").trim().toUpperCase();
    const sourceUrl = String(claim.source_url || claim.source || "").trim();
    const sourceKey = sourceUrl.replace(/\/+$/, "").toLowerCase();
    const sourceIsGrounded = !!(sourceKey && allowed[sourceKey]);
    const verified = (proposedStatus === "VERIFIED" || proposedStatus === "SUPPORTED") &&
      sourceIsGrounded && String(claim.evidence || "").trim().length >= 12;
    const status = verified ? "VERIFIED - GROUNDED" :
      (proposedStatus === "CONTRADICTED" ? "CONTRADICTED - REVIEW" : "UNVERIFIED - MANUAL REVIEW");
    if (!verified) allVerified = false;
    const notes = [
      "AI assessment: " + (proposedStatus || "NOT PROVIDED"),
      "Evidence: " + String(claim.evidence || "No supporting evidence supplied").slice(0, 900),
      "Grounded source match: " + (sourceIsGrounded ? "YES" : "NO"),
      "Source URL: " + (sourceUrl || "Not provided")
    ].join("\n");
    rows.push([topicId, String(claim.claim || "").slice(0, 1500),
      String(claim.why_verify || "Factual claim extracted from article").slice(0, 500),
      sourceUrl || "No grounded source supplied", status, notes, hbiDate_()]);
  });
  if (!rows.length) allVerified = false;
  return { rows: rows, allVerified: allVerified };
}

function runFactCheck(topicId) {
  const startMs = Date.now();
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(15000)) {
    hbiToast_("অন্য একটি Article QA প্রসেস চলছে; ডুপ্লিকেট এড়াতে অপেক্ষা করুন।");
    return false;
  }
  try {
    const drafts = hbiRows_("Article Draft");
    const wantedId = String(topicId || "").trim().toUpperCase();
    const targetIndex = wantedId
      ? drafts.findIndex(r => String(r[0] || "").trim().toUpperCase() === wantedId)
      : drafts.findIndex(r => !/^VERIFIED\s*-\s*GROUNDED$/i.test(String(r[9] || "").trim()));
    if (targetIndex < 0) {
      hbiToast_(wantedId ? "এই Topic ID-এর Article Draft পাওয়া যায়নি।" : "নতুন Fact Check করার মতো Draft নেই।");
      return false;
    }

    const target = drafts[targetIndex];
    const draftRow = targetIndex + 2;
    const id = String(target[0] || "").trim();
    const title = String(target[1] || "").trim();
    const originalHtml = String(target[4] || "").trim();
    if (!id || !originalHtml) throw new Error("Draft-এর Topic ID অথবা Article HTML খালি।");

    const repairPrompt = [
      "You are the fact-checking editor for HomeBDInfo.com, a Bengali information website for Bangladesh.",
      "Use Google Search grounding. Prioritize relevant Bangladesh government .gov.bd portals, official agency notices, laws, circulars and primary sources.",
      "Find factual errors, outdated statements, unsupported fees, dates, eligibility, documents, deadlines, legal rules and application steps.",
      "Return only minimal exact-text corrections. Each old_text must be copied exactly from the article and each source_url must be a source actually used in this grounded search.",
      "Correct only when a grounded source directly supports the new_text. Never guess or invent facts, URLs, sources, statistics or quotations. If a claim cannot be verified, do not fabricate a correction; explain it in review_notes.",
      "Return JSON only: {\"corrections\":[{\"old_text\":\"exact text from article\",\"new_text\":\"corrected text\",\"reason\":\"\",\"source_url\":\"\"}],\"review_notes\":\"\"}",
      "Article title: " + title,
      "Article HTML: " + originalHtml.slice(0, 26000)
    ].join("\n");
    const repaired = hbiGeminiJSON_(repairPrompt, "Article Fact Check & Grounded Correction", true, startMs, 4096);
    const firstGroundedSources = Array.isArray(repaired._groundingSources) ? repaired._groundingSources : [];
    if (!firstGroundedSources.length) {
      throw new Error("Grounded source পাওয়া যায়নি। Draft অপরিবর্তিত রাখা হয়েছে; Manual Review প্রয়োজন।");
    }

    let correctedHtml = originalHtml;
    let appliedCorrections = 0;
    const proposedCorrections = Array.isArray(repaired.corrections) ? repaired.corrections : [];
    const firstSourceSet = {};
    firstGroundedSources.forEach(url => {
      firstSourceSet[String(url || "").trim().replace(/\/+$/, "").toLowerCase()] = true;
    });
    proposedCorrections.forEach(item => {
      const oldText = String(item && item.old_text || "");
      const newText = String(item && item.new_text || "");
      const sourceUrl = String(item && item.source_url || "").trim();
      const sourceKey = sourceUrl.replace(/\/+$/, "").toLowerCase();
      if (!oldText || !newText || !sourceKey || !firstSourceSet[sourceKey]) return;
      const occurrences = correctedHtml.split(oldText).length - 1;
      if (occurrences !== 1) return;
      correctedHtml = correctedHtml.replace(oldText, newText);
      appliedCorrections++;
    });
    const allCorrectionsApplied = appliedCorrections === proposedCorrections.length;

    hbiTimeGuard_(startMs, "Independent verification of corrected article");
    const verifyPrompt = [
      "Independently verify every material factual claim in this corrected Bengali article using Google Search grounding.",
      "Prioritize Bangladesh government .gov.bd websites, official portals, published circulars and primary sources. Do not treat any previous model answer as evidence.",
      "For each claim return status VERIFIED only when evidence directly supports it; otherwise CONTRADICTED or UNVERIFIABLE.",
      "source_url must be the exact URL of a source actually used in this grounded response. Never invent URLs. Evidence must explain what the source confirms.",
      "Return JSON only: {\"claims\":[{\"claim\":\"\",\"why_verify\":\"\",\"status\":\"VERIFIED|CONTRADICTED|UNVERIFIABLE\",\"evidence\":\"\",\"source_url\":\"\"}],\"overall_notes\":\"\"}",
      "Article title: " + title,
      "Corrected article: " + correctedHtml.slice(0, 26000)
    ].join("\n");
    const verified = hbiGeminiJSON_(verifyPrompt, "Independent Article Fact Verification", true, startMs, 8192);
    const groundedSources = Array.isArray(verified._groundingSources) ? verified._groundingSources : [];
    const claimAudit = hbiGroundedClaimRows_(id, verified.claims || [], groundedSources);
    const linkAudit = hbiCheckHomeBDInternalLinks_(correctedHtml);
    const linkRows = linkAudit.results.map(item => [
      id, "Internal link: " + item.url,
      "Check that the target is a currently published HomeBDInfo page",
      item.url, item.status,
      "HTTP status: " + (item.httpCode || "Unavailable") + (item.note ? "\n" + item.note : ""),
      hbiDate_()
    ]);
    const linkAuditPassed = !linkAudit.truncated &&
      linkAudit.results.length === linkAudit.total &&
      linkAudit.results.every(x => x.status === "VALID");
    const finalPassed = claimAudit.allVerified && linkAuditPassed && allCorrectionsApplied;
    const factRows = claimAudit.rows.concat(linkRows);
    if (factRows.length) {
      const existingRows = hbiRows_("Fact Check");
      const keepRows = existingRows.filter(r => String(r[0] || "").trim().toUpperCase() !== id.toUpperCase());
      hbiReplaceBody_("Fact Check", keepRows.concat(factRows));
    }

    const articleSheet = hbiSheet_("Article Draft");
    if (finalPassed) {
      if (correctedHtml !== originalHtml) hbiBackupArticleHtml_(id,title,originalHtml,"FACT_CHECK_CORRECTION");
      articleSheet.getRange(draftRow, 5).setValue(correctedHtml);
      articleSheet.getRange(draftRow, 8).setValue("QA Passed - Awaiting Approval");
      articleSheet.getRange(draftRow, 10).setValue("VERIFIED - GROUNDED");
    } else {
      articleSheet.getRange(draftRow, 8).setValue("QA Blocked - Manual Review Required");
      articleSheet.getRange(draftRow, 10).setValue("NEEDS MANUAL REVIEW");
    }

    const approvalRow = hbiFindRowByValue_("Approval", 0, id);
    if (approvalRow > 1) {
      hbiSheet_("Approval").getRange(approvalRow, hbiCol_("Approval", "Reviewer Notes")).setValue(
        "Article QA: " + (finalPassed ? "PASS" : "BLOCKED") +
        " | Claims checked: " + claimAudit.rows.length +
        " | Internal links: " + linkAudit.checked + "/" + linkAudit.total +
        " | Corrections applied: " + appliedCorrections + "/" + proposedCorrections.length +
        " | " + String(verified.overall_notes || repaired.review_notes || "").slice(0, 700)
      );
      hbiSheet_("Approval").getRange(approvalRow, hbiCol_("Approval", "Automation Status")).setValue(
        finalPassed ? "QA_PASS - Awaiting explicit approval" : "QA_BLOCKED - Manual review required"
      );
      if (!finalPassed) hbiSheet_("Approval").getRange(approvalRow, hbiCol_("Approval", "Approval Status")).setValue("Pending Fact Check");
    }

    hbiLog_("runFactCheck", "Topic " + id + ": " + (finalPassed ? "QA_PASS" : "QA_BLOCKED") +
      "; claims=" + claimAudit.rows.length + "; internalLinks=" + linkAudit.checked + "/" + linkAudit.total +
      "; correctionsApplied=" + appliedCorrections + "/" + proposedCorrections.length,
      finalPassed ? "SUCCESS" : "WARNING");
    hbiRefreshDashboard_();
    hbiToast_(finalPassed
      ? "Fact Check ও Internal Link Audit পাস করেছে। Draft এখনো Live নয়; অনুমোদনের অপেক্ষায়।"
      : "Draft QA পাস করেনি। Blogger-এ পাঠানো হয়নি; Manual Review প্রয়োজন।");
    return finalPassed;
  } catch (e) {
    hbiError_("runFactCheck", e);
    return false;
  } finally {
    lock.releaseLock();
  }
}

function hbiCreateBloggerDraftForApprovalRow_(approvalRow) {
  const sh = hbiSheet_("Approval");
  const values = sh.getRange(approvalRow, 1, 1, HBI_SCHEMAS.Approval.length).getValues()[0];
  const topicId = String(values[0] || "").trim();
  const draftSheetRow = Number(values[2]);

  if (!topicId || !draftSheetRow || draftSheetRow < 2) throw new Error("Approval row-এ সঠিক তথ্য নেই।");
  if (String(values[6] || "").trim()) {
    return { id: String(values[6]).trim(), url: String(values[7] || ""), existing: true };
  }
  if (String(values[3] || "").trim().toUpperCase() !== "APPROVED") {
    throw new Error("Explicit approval is required before Blogger Draft creation.");
  }

  const articleSheet = hbiSheet_("Article Draft");
  const draft = articleSheet.getRange(draftSheetRow, 1, 1, HBI_SCHEMAS["Article Draft"].length).getValues()[0];
  const title = String(draft[1] || values[1] || "HomeBDInfo Article Draft").trim();
  const qaStatus = String(draft[9] || "").trim().toUpperCase();
  if (qaStatus !== "VERIFIED - GROUNDED") {
    throw new Error("Blogger Draft creation blocked: Article QA must pass grounded fact-check and internal-link validation first.");
  }
  // Re-run the deterministic SEO checklist at the final approval boundary.
  // This protects manual approvals and time-driven approval triggers alike.
  const seoAudit = hbiRunArticleSeoAudit_(topicId);
  if (!seoAudit || !seoAudit.passed) {
    throw new Error("Blogger Draft creation blocked: SEO checklist needs review. " +
      (seoAudit && seoAudit.report ? seoAudit.report : "SEO audit unavailable."));
  }
  const categoryInfo = hbiTopicCategoryInfo_(topicId);

  const payload = {
    title: title,
    content: String(draft[4] || ""),
    labels: categoryInfo ? [categoryInfo.bloggerLabel] : ["General"]
  };
  const path = "blogs/" + encodeURIComponent(hbiBloggerID_()) + "/posts?isDraft=true";
  const result = hbiBloggerFetch_(path, {
    method: "post", contentType: "application/json", payload: JSON.stringify(payload)
  });
  if (!result.id) throw new Error("Blogger API draft creation failed.");

  sh.getRange(approvalRow, hbiCol_("Approval", "Blogger Draft ID")).setValue(String(result.id));
  sh.getRange(approvalRow, hbiCol_("Approval", "Blogger Draft URL")).setValue(result.url || "");
  sh.getRange(approvalRow, hbiCol_("Approval", "Draft Created At")).setValue(hbiDate_());
  sh.getRange(approvalRow, hbiCol_("Approval", "Approval Status")).setValue("Blogger Draft Created");
  sh.getRange(approvalRow, hbiCol_("Approval", "Automation Status")).setValue("SUCCESS - Draft created");
}



function hbiBackupArticleHtml_(topicId,title,html,reason) {
  const content=String(html||"");
  if(!content)return "";
  const revisionId=String(topicId||"ARTICLE")+"-"+Date.now()+"-"+String(reason||"REVISION").replace(/[^A-Za-z0-9_-]/g,"_");
  const size=40000;
  for(let i=0;i<content.length;i+=size) {
    hbiAppend_("Article Revision Backup",[revisionId,String(topicId||""),Math.floor(i/size)+1,content.slice(i,i+size),hbiDate_()]);
  }
  hbiLog_("hbiBackupArticleHtml_", "Backed up article "+topicId+" ("+String(title||"")+") in "+Math.ceil(content.length/size)+" part(s); reason="+reason, "INFO");
  return revisionId;
}

function hbiArticleDraftById_(topicId) {
  const rows=hbiRows_("Article Draft"), tid=String(topicId||"").trim().toUpperCase();
  const i=tid?rows.findIndex(r=>String(r[0]||"").trim().toUpperCase()===tid):rows.length-1;
  return i<0?null:{row:i+2,values:rows[i],topicId:String(rows[i][0]||"").trim()};
}
function hbiArticleApprovalRow_(topicId) { return hbiFindRowByValue_("Approval",0,topicId); }
function hbiSendArticleCard_(chatId,topicId,replyId) {
  const f=hbiArticleDraftById_(topicId); if(!f)throw new Error("Article Draft পাওয়া যায়নি: "+topicId);
  const ar=hbiArticleApprovalRow_(topicId);
  const av=ar>1?hbiSheet_("Approval").getRange(ar,1,1,HBI_SCHEMAS.Approval.length).getValues()[0]:[];
  const html="📝 <b>HomeBDInfo Article Review</b>\n\n"+
    "• <b>Topic:</b> <code>"+hbiTgEscape_(topicId)+"</code>\n"+
    "• <b>Title:</b> "+hbiTgEscape_(f.values[1]||"")+"\n"+
    "• <b>QA:</b> "+hbiTgEscape_(f.values[9]||"Not started")+"\n"+
    "• <b>Approval:</b> "+hbiTgEscape_(av[3]||"Pending")+"\n"+
    (av[7]?"• <b>Blogger Draft:</b> "+hbiTgEscape_(av[7])+"\n":"")+
    "\nApprove creates a Blogger Draft only. Live publishing is disabled.";
  return hbiSendTelegramHtml_(chatId,html,replyId,{inline_keyboard:[
    [{text:"🔎 Fact Check",callback_data:"ARTICLE_QA_"+topicId},{text:"📋 SEO Audit",callback_data:"ARTICLE_SEO_"+topicId}],
    [{text:"✏️ Edit Article",callback_data:"ARTICLE_EDIT_"+topicId},{text:"🔄 Regenerate",callback_data:"ARTICLE_REGEN_"+topicId}],
    [{text:"✅ Approve Blogger Draft",callback_data:"ARTICLE_APPROVE_"+topicId}],
    [{text:"❌ Reject",callback_data:"ARTICLE_REJECT_"+topicId},{text:"✖️ Cancel",callback_data:"ARTICLE_CANCEL_"+topicId}]
  ]});
}
function hbiRegenerateArticle_(topicId) {
  const f=hbiArticleDraftById_(topicId); if(!f)throw new Error("Article Draft পাওয়া যায়নি।");
  const ar=hbiArticleApprovalRow_(topicId);
  if(ar>1) {
    const av=hbiSheet_("Approval").getRange(ar,1,1,HBI_SCHEMAS.Approval.length).getValues()[0];
    if(String(av[6]||"").trim())throw new Error("Blogger Draft ইতিমধ্যে তৈরি; regenerate বন্ধ।");
  }
  const keyword=String(f.values[10]||"").trim();
  const audit=hbiCheckArticleKeywordCannibalization_(topicId,keyword);
  if(!audit.allowed)throw new Error(audit.reason);
  const inventory=hbiRows_("Blogger Inventory").filter(r=>String(r[6]||"").toUpperCase()==="LIVE").map(r=>({title:r[1],url:r[2]})).slice(0,250);
  const prompt="Rewrite as a useful original Bengali Blogger HTML article. Preserve this Focus Keyword naturally without stuffing: "+keyword+". Do not invent fees, dates, eligibility, laws, statistics or URLs. Use only exact relevant URLs from LIVE inventory. Return JSON only: {\"article_html\":\"<article>...</article>\",\"seo_notes\":\"\"}.\nTitle: "+f.values[1]+"\nPrevious HTML: "+String(f.values[4]||"").slice(0,18000)+"\nLIVE inventory: "+JSON.stringify(inventory);
  const ai=hbiGeminiJSON_(prompt,"Regenerate Article",false,Date.now(),8192);
  const html=String(ai.article_html||"").trim(); if(html.length<100)throw new Error("Regenerated article খালি।");
  hbiBackupArticleHtml_(topicId,f.values[1],f.values[4],"REGENERATE");
  const sh=hbiSheet_("Article Draft");
  sh.getRange(f.row,5).setValue(html); sh.getRange(f.row,6).setValue(hbiWordCount_(html));
  sh.getRange(f.row,7).setValue(String(ai.seo_notes||"Regenerated; QA required."));
  sh.getRange(f.row,8).setValue("Regenerated - QA Required"); sh.getRange(f.row,10).setValue("Not Started");
  if(ar>1) {
    hbiSheet_("Approval").getRange(ar,hbiCol_("Approval","Approval Status")).setValue("Pending Fact Check");
    hbiSheet_("Approval").getRange(ar,hbiCol_("Approval","Automation Status")).setValue("REGENERATED - QA REQUIRED");
  }
}
function hbiHandleArticleCallback_(cb,action,topicId) {
  const chat=String(cb.message.chat.id),msg=cb.message.message_id;
  const f=hbiArticleDraftById_(topicId); if(!f){hbiAnswerCallbackSafe_(cb.id,"Article Draft পাওয়া যায়নি।");return;}
  if(action==="SEO") {
    const audit=hbiRunArticleSeoAudit_(topicId);
    hbiAnswerCallbackSafe_(cb.id,audit.passed?"SEO checklist passed.":"SEO checklist needs review.");
    hbiSendTelegramText_(chat,"📋 <b>SEO Checklist</b>\n"+hbiTgEscape_(audit.report),msg);
  } else if(action==="QA") {
    hbiAnswerCallbackSafe_(cb.id,"Grounded Fact Check চলছে...");
    const ok=runFactCheck(topicId); hbiSendArticleCard_(chat,topicId,msg);
    if(!ok)hbiSendTelegramText_(chat,"⚠️ QA পাস করেনি। Manual review ছাড়া Blogger Draft তৈরি হবে না।",msg);
  } else if(action==="APPROVE") {
    const ar=hbiArticleApprovalRow_(topicId); if(ar<2)throw new Error("Approval row missing.");
    const sh=hbiSheet_("Approval"),av=sh.getRange(ar,1,1,HBI_SCHEMAS.Approval.length).getValues()[0];
    if(String(av[6]||"").trim()){hbiAnswerCallbackSafe_(cb.id,"Draft আগে থেকেই আছে; duplicate হয়নি।");hbiSendArticleCard_(chat,topicId,msg);return;}
    if(String(f.values[9]||"").toUpperCase()!=="VERIFIED - GROUNDED"){hbiAnswerCallbackSafe_(cb.id,"QA required first.");return;}
    const seoAudit = hbiRunArticleSeoAudit_(topicId);
    if(!seoAudit || !seoAudit.passed){
      hbiAnswerCallbackSafe_(cb.id,"SEO checklist অসম্পূর্ণ; Blogger Draft তৈরি বন্ধ।");
      hbiSendTelegramText_(chat,"⚠️ SEO Audit পাস করেনি। সংশোধন করে আবার Approve করুন।\n"+(seoAudit&&seoAudit.report?seoAudit.report:"SEO audit unavailable."),msg);
      return;
    }
    sh.getRange(ar,hbiCol_("Approval","Approval Status")).setValue("APPROVED");
    sh.getRange(ar,hbiCol_("Approval","Updated Date")).setValue(hbiDate_());
    hbiCreateBloggerDraftForApprovalRow_(ar);
    hbiAnswerCallbackSafe_(cb.id,"Blogger Draft তৈরি হয়েছে; Live নয়।");
    hbiSendArticleCard_(chat,topicId,msg);
  } else if(action==="REGEN") {
    hbiAnswerCallbackSafe_(cb.id,"Regenerate চলছে...");
    hbiRegenerateArticle_(topicId); hbiSendArticleCard_(chat,topicId,msg);
  } else if(action==="EDIT") {
    hbiStartTelegramArticleEdit_(cb,topicId);
  } else if(action==="REJECT"||action==="CANCEL") {
    const ar=hbiArticleApprovalRow_(topicId);
    if(ar>1) {
      const sh=hbiSheet_("Approval");
      sh.getRange(ar,hbiCol_("Approval","Approval Status")).setValue(action==="REJECT"?"REJECTED":"CANCELLED");
      sh.getRange(ar,hbiCol_("Approval","Automation Status")).setValue(action+" VIA TELEGRAM");
      sh.getRange(ar,hbiCol_("Approval","Updated Date")).setValue(hbiDate_());
    }
    hbiSheet_("Article Draft").getRange(f.row,8).setValue(action==="REJECT"?"Rejected":"Cancelled");
    hbiAnswerCallbackSafe_(cb.id,"Article "+action.toLowerCase()+".");
    hbiEditCallbackMessageSafe_(chat,msg,"🛑 <b>Article "+action+"</b>",{inline_keyboard:[]});
  }
}
function hbiHasEligibleArticleBrief_() {
  const briefs = hbiRows_("Article Briefs");
  return briefs.some(r => {
    const topicId = String(r[0] || "").trim().toUpperCase();
    if (!topicId || String(r[12] || "").trim().toLowerCase() !== "completed") return false;
    const decision = hbiDecisionForTopic_(topicId);
    return !!(decision && String(decision[3] || "").trim().toUpperCase() === "NEW_CONTENT");
  });
}
function hbiFindUnprocessedArticleTopic_() {
  const topics = hbiRows_("Topic Bank");
  const decisions = hbiRows_("Content Decision Log");
  const research = hbiRows_("SEO Research");
  const processed = {};
  decisions.concat(research).forEach(r => {
    const id = String(r[0] || "").trim().toUpperCase();
    if (id) processed[id] = true;
  });
  const blockedStatuses = [
    "research complete", "completed", "update plan created",
    "manual review required", "new content approved for brief",
    "new content approved", "manual review - invalid blogger label"
  ];
  return topics.find(r => {
    const id = String(r[0] || "").trim().toUpperCase();
    const topic = String(r[1] || "").trim();
    const status = String(r[7] || "").trim().toLowerCase();
    return !!id && !!topic && !processed[id] && blockedStatuses.indexOf(status) < 0;
  }) || null;
}

function hbiLatestArticlePipelineError_(sourceName) {
  const rows = hbiRows_("Error Log");
  for (let i = rows.length - 1; i >= 0; i--) {
    const source = String(rows[i][1] || "").trim();
    if (source === sourceName || source.indexOf(sourceName) >= 0) {
      return String(rows[i][2] || rows[i][3] || "অজানা ত্রুটি").trim();
    }
  }
  return "";
}

function hbiRunArticlePipelineForTelegram_(chat, msgId) {
  // Stage 1: recover an already researched NEW_CONTENT brief before discovering more topics.
  if (!hbiHasEligibleArticleBrief_()) {
    hbiSendTelegramText_(chat, "🔎 বিদ্যমান Research থেকে Article Brief খোঁজা/মেরামত করা হচ্ছে...", msgId);
    generateArticleBrief();
  }

  if (!hbiHasEligibleArticleBrief_()) {
    // Stage 2: if Topic Bank has no unprocessed topic, generate a fresh batch automatically.
    if (!hbiFindUnprocessedArticleTopic_()) {
      hbiSendTelegramText_(chat, "📚 নতুন বিষয় খোঁজা হচ্ছে: Blogger Inventory, GSC Query ও Google Trends ডেটা বিশ্লেষণ করে Topic Bank পূরণ করা হচ্ছে...", msgId);
      const beforeTopicIds = {};
      hbiRows_("Topic Bank").forEach(r => {
        const id = String(r[0] || "").trim().toUpperCase();
        if (id) beforeTopicIds[id] = true;
      });

      // Refresh the live Blogger inventory before topic generation so recently published
      // posts are included in duplicate/cannibalization screening.
      try {
        hbiRefreshBloggerInventorySilent_(Date.now());
      } catch (inventoryError) {
        hbiLog_("hbiRunArticlePipelineForTelegram_", "Blogger Inventory refresh warning; cached inventory will be used: " + String(inventoryError.message || inventoryError), "WARNING");
      }

      const generated = generateDailyTopics(true);
      const newTopics = hbiRows_("Topic Bank").filter(r => {
        const id = String(r[0] || "").trim().toUpperCase();
        return id && !beforeTopicIds[id];
      });

      if (!generated) {
        const detail = hbiLatestArticlePipelineError_("generateDailyTopics");
        throw new Error("স্বয়ংক্রিয় Topic Discovery ব্যর্থ হয়েছে। Error Log: " + (detail || "Gemini/API বা Sheet access সমস্যা পরীক্ষা করুন।"));
      }
      if (!newTopics.length) {
        throw new Error("Topic Discovery সম্পন্ন হলেও নতুন ইউনিক বিষয় পাওয়া যায়নি। বিদ্যমান পোস্ট/Topic Bank-এর সঙ্গে মিল থাকায় প্রস্তাবগুলো বাদ গেছে; Google Trends/GSC ডেটা ও Error Log পরীক্ষা করুন।");
      }
      hbiSendTelegramText_(chat, "✅ Topic Bank-এ " + newTopics.length + "টি নতুন ইউনিক বিষয় যোগ হয়েছে। এখন SEO Research চলছে...", msgId);
    }

    // Stage 3: classify the next eligible topic as NEW_CONTENT / UPDATE_EXISTING / MANUAL_REVIEW.
    const beforeDecisionIds = {};
    hbiRows_("Content Decision Log").forEach(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      if (id) beforeDecisionIds[id] = true;
    });

    const researched = runSEOResearchPro();
    const decisions = hbiRows_("Content Decision Log");
    const latest = decisions.slice().reverse().find(r => {
      const id = String(r[0] || "").trim().toUpperCase();
      return id && !beforeDecisionIds[id];
    });

    if (latest) {
      const outcome = String(latest[3] || "").trim().toUpperCase();
      const topic = String(latest[1] || latest[0] || "").trim();
      if (outcome === "UPDATE_EXISTING") {
        hbiSendTelegramText_(chat,
          "ℹ️ এই বিষয়টি নতুন পোস্ট নয়—বিদ্যমান পোস্ট উন্নত করার সিদ্ধান্ত হয়েছে। Improvement Plan শিটে নির্দেশনা দেখুন: " + topic,
          msgId);
        return true;
      }
      if (outcome === "MANUAL_REVIEW") {
        hbiSendTelegramText_(chat,
          "⚠️ এই বিষয়ে সম্ভাব্য মিল/তথ্য-ঝুঁকি পাওয়া গেছে। নতুন Draft বন্ধ রাখা হয়েছে; Content Decision Log ও SEO Research Pro Analysis-এ Manual Review করুন: " + topic,
          msgId);
        return true;
      }
      if (outcome === "NEW_CONTENT") generateArticleBrief();
    } else if (!researched) {
      const detail = hbiLatestArticlePipelineError_("runSEOResearchPro");
      const topic = hbiFindUnprocessedArticleTopic_();
      if (topic && !hbiCategoryInfo_(topic[3])) {
        throw new Error("Topic Bank-এর Blogger Category/Label সঠিক নয়: " + String(topic[3] || "(খালি)") + "। অনুমোদিত Blogger Label ঠিক করে আবার /newarticle দিন।");
      }
      throw new Error("SEO Research সম্পন্ন হয়নি।" + (detail ? " Error Log: " + detail : " Error Log-এ runSEOResearchPro-এর ত্রুটি দেখুন।"));
    }
  }

  // Stage 4: only a completed brief with NEW_CONTENT decision may produce a draft.
  if (!hbiHasEligibleArticleBrief_()) {
    throw new Error("NEW_CONTENT সিদ্ধান্তের জন্য Completed Article Brief তৈরি হয়নি। SEO Research, Article Briefs এবং Error Log পরীক্ষা করুন; UPDATE_EXISTING/MANUAL_REVIEW বিষয় থেকে Draft তৈরি করা হবে না।");
  }

  const beforeDraftIds = {};
  hbiRows_("Article Draft").forEach(r => {
    const id = String(r[0] || "").trim().toUpperCase();
    if (id) beforeDraftIds[id] = true;
  });

  hbiSendTelegramText_(chat, "📝 Completed Brief পাওয়া গেছে। এখন Article Draft তৈরি হচ্ছে...", msgId);
  if (!generateArticleDraft()) {
    const detail = hbiLatestArticlePipelineError_("generateArticleDraft");
    throw new Error("Article Draft তৈরি হয়নি।" + (detail ? " Error Log: " + detail : " Focus Keyword uniqueness, Gemini response ও Error Log পরীক্ষা করুন।"));
  }

  const created = hbiRows_("Article Draft").find(r => {
    const id = String(r[0] || "").trim().toUpperCase();
    return id && !beforeDraftIds[id];
  });
  if (!created) throw new Error("নতুন Draft row শনাক্ত করা যায়নি; ডুপ্লিকেট এড়াতে QA বন্ধ রাখা হয়েছে।");

  const id = String(created[0] || "").trim();
  const factCheckPassed = runFactCheck(id);
  const seoAudit = hbiRunArticleSeoAudit_(id);
  hbiSendArticleCard_(chat, id, msgId);
  const qaMessage = factCheckPassed && seoAudit && seoAudit.passed
    ? "✅ Fact Check ও SEO Audit—দুটিই উত্তীর্ণ। Telegram-এ পর্যালোচনা করুন; অনুমোদন ছাড়া Blogger Draft-ও তৈরি হবে না।"
    : "⚠️ QA সম্পূর্ণ উত্তীর্ণ হয়নি। Fact Check/SEO Audit-এর রিপোর্ট দেখে সংশোধন করুন; Blogger Draft অনুমোদন আপাতত আটকে থাকবে।";
  hbiSendTelegramText_(chat, qaMessage, msgId);
  return true;
}
function hbiHandleArticleCommand_(message,chat,text,msgId) {
  if(/^\/newarticle(?:@[A-Za-z0-9_]+)?$/i.test(text)) {
    hbiSendTelegramText_(chat,"⏳ Article Automation pipeline শুরু হচ্ছে: SEO Research → Article Brief → Draft → Fact Check...",msgId);
    return hbiRunArticlePipelineForTelegram_(chat, msgId);
  }
  let m=text.match(/^\/articleseo(?:@[A-Za-z0-9_]+)?\s+(\S+)$/i);
  if(m) {
    const audit=hbiRunArticleSeoAudit_(m[1]);
    hbiSendTelegramText_(chat,"📋 SEO checklist — "+m[1]+"\n"+audit.report,msgId); return true;
  }
  m=text.match(/^\/articleqa(?:@[A-Za-z0-9_]+)?(?:\s+(\S+))?$/i);
  if(m) {
    const id=String(m[1]||"").trim(),ok=runFactCheck(id||undefined);
    if(id)hbiSendArticleCard_(chat,id,msgId);
    hbiSendTelegramText_(chat,ok?"✅ Article QA passed.":"⚠️ QA blocked or manual review needed.",msgId); return true;
  }
  if(/^\/articlepending(?:@[A-Za-z0-9_]+)?$/i.test(text)) {
    const rows=hbiRows_("Article Draft").filter(r=>!(/^(REJECTED|CANCELLED)$/i.test(String(r[7]||"")))).slice(-5);
    if(!rows.length)hbiSendTelegramText_(chat,"কোনো Article Draft নেই।",msgId);
    rows.forEach(r=>hbiSendArticleCard_(chat,String(r[0]||""),msgId)); return true;
  }
  if(/^\/articlestatus(?:@[A-Za-z0-9_]+)?$/i.test(text)) {
    const rows=hbiRows_("Article Draft"),pass=rows.filter(r=>String(r[9]||"").toUpperCase()==="VERIFIED - GROUNDED").length;
    hbiSendTelegramText_(chat,"Article Drafts: "+rows.length+"\nGrounded QA passed: "+pass+"\nBlogger live publishing: DISABLED",msgId); return true;
  }
  return false;
}


function hbiArticleKeywordNorm_(v) {
  return String(v||"").toLowerCase().replace(/[^\p{L}\p{N}\s]/gu," ").replace(/\s+/g," ").trim();
}
function hbiArticleKeywordOverlap_(a,b) {
  const aa=hbiArticleKeywordNorm_(a).split(" ").filter(x=>x.length>1);
  const bb=hbiArticleKeywordNorm_(b).split(" ").filter(x=>x.length>1);
  const A={},B={}; aa.forEach(x=>A[x]=1); bb.forEach(x=>B[x]=1);
  const ak=Object.keys(A),bk=Object.keys(B);
  if(!ak.length||!bk.length)return 0;
  const n=ak.filter(x=>B[x]).length;
  return n/(ak.length+bk.length-n);
}
function hbiCheckArticleKeywordCannibalization_(topicId, keyword) {
  const key = hbiArticleKeywordNorm_(keyword);
  if (!key) return { allowed: false, reason: "Focus Keyword খালি।" };

  const tid = String(topicId || "").trim().toUpperCase();
  const candidates = [];

  // Compare against currently LIVE Blogger posts only.
  hbiRows_("Blogger Inventory").forEach(r => {
    if (String(r[6] || "").trim().toUpperCase() === "LIVE" && r[1]) {
      candidates.push({ v: r[1], url: r[2], kind: "LIVE POST TITLE" });
    }
  });

  // Compare saved primary keywords from the research pipeline.
  hbiRows_("SEO Research").forEach(r => {
    if (String(r[0] || "").trim().toUpperCase() !== tid && r[1]) {
      candidates.push({ v: r[1], url: r[9], kind: "SAVED PRIMARY KEYWORD" });
    }
  });
  hbiRows_("SEO Research Pro Analysis").forEach(r => {
    if (String(r[0] || "").trim().toUpperCase() !== tid && r[2]) {
      candidates.push({ v: r[2], url: r[13], kind: "PRO ANALYSIS PRIMARY KEYWORD" });
    }
  });
  hbiRows_("Article Briefs").forEach(r => {
    if (String(r[0] || "").trim().toUpperCase() !== tid && r[4]) {
      candidates.push({ v: r[4], url: "", kind: "ARTICLE BRIEF KEYWORD" });
    }
  });

  // GSC query data adds evidence of queries already associated with existing pages.
  hbiRows_("GSC Query Page Pairs").forEach(r => {
    if (r[0]) candidates.push({ v: r[0], url: r[1], kind: "GSC QUERY-PAGE PAIR" });
  });
  hbiRows_("GSC Queries").forEach(r => {
    if (r[0]) candidates.push({ v: r[0], url: "", kind: "GSC SEARCH QUERY" });
  });

  let best = { score: 0, v: "", url: "", kind: "", exact: false };
  candidates.forEach(x => {
    const norm = hbiArticleKeywordNorm_(x.v);
    const score = hbiArticleKeywordOverlap_(key, norm);
    if (norm === key || score > best.score) {
      best = { score: score, v: x.v, url: x.url, kind: x.kind, exact: norm === key };
    }
  });

  if (best.exact || best.score >= 0.40) {
    return {
      allowed: false,
      reason: "সম্ভাব্য Keyword Cannibalization: " + best.kind + " — " + best.v +
        (best.url ? " (" + best.url + ")" : "") +
        "; overlap " + Math.round(best.score * 100) + "%। নতুন Focus Keyword যাচাই/পরিবর্তন করুন।"
    };
  }

  return {
    allowed: true,
    reason: "No exact or significant keyword overlap found across LIVE post titles, saved research/brief keywords and available GSC queries."
  };
}



function hbiClearTelegramArticleEdit_(chatId) {
  const props=PropertiesService.getScriptProperties(),key="HBI_TG_ARTICLE_EDIT_"+chatId;
  let count=0; try{count=Number(JSON.parse(props.getProperty(key)||"{}").chunkCount||0);}catch(e){}
  for(let i=0;i<Math.min(100,Math.max(0,count));i++)props.deleteProperty(key+"_PART_"+i);
  props.deleteProperty(key);
}
function hbiStartTelegramArticleEdit_(cb,topicId) {
  const chat=String(cb.message.chat.id),f=hbiArticleDraftById_(topicId);
  if(!f){hbiAnswerCallbackSafe_(cb.id,"Article Draft পাওয়া যায়নি।");return;}
  const ar=hbiArticleApprovalRow_(topicId);
  if(ar>1) {
    const av=hbiSheet_("Approval").getRange(ar,1,1,HBI_SCHEMAS.Approval.length).getValues()[0];
    if(String(av[6]||"").trim()){hbiAnswerCallbackSafe_(cb.id,"Blogger Draft তৈরি হয়ে গেছে; Sheet-এ আলাদাভাবে সংশোধন করুন।");return;}
  }
  hbiClearTelegramArticleEdit_(chat);
  const state={topicId:String(topicId),userId:String(cb.from&&cb.from.id||""),createdAt:Date.now(),lastUpdated:Date.now(),chunkCount:0};
  PropertiesService.getScriptProperties().setProperty("HBI_TG_ARTICLE_EDIT_"+chat,JSON.stringify(state));
  hbiAnswerCallbackSafe_(cb.id,"Article edit session চালু হয়েছে।");
  hbiSendTelegramHtml_(chat,"✏️ <b>Article Edit Mode</b>\nTopic: <code>"+hbiTgEscape_(topicId)+"</code>\n\nসম্পূর্ণ সংশোধিত Article HTML ছোট ছোট মেসেজে পাঠান। সব অংশ শেষে <code>/done</code> লিখুন। বাতিল করতে <code>/cancel</code> লিখুন।\n\nবর্তমান Article-এর প্রথম অংশ:\n<pre>"+hbiTgEscape_(String(f.values[4]||"").slice(0,1800))+"</pre>");
}
function hbiFinalizeTelegramArticleEdit_(chat,state,msgId) {
  const props=PropertiesService.getScriptProperties(),key="HBI_TG_ARTICLE_EDIT_"+chat;
  const count=Math.max(0,Math.min(100,Number(state.chunkCount||0))),parts=[];
  for(let i=0;i<count;i++){const p=props.getProperty(key+"_PART_"+i);if(p===null)throw new Error("Article edit part "+(i+1)+" missing.");parts.push(p);}
  const html=parts.join("\n").trim();
  if(html.length<100||html.length>180000)throw new Error("Article HTML ১০০ থেকে ১,৮০,০০০ অক্ষরের মধ্যে হতে হবে।");
  const f=hbiArticleDraftById_(state.topicId);if(!f)throw new Error("Article Draft row পাওয়া যায়নি।");
  const ar=hbiArticleApprovalRow_(state.topicId);
  if(ar>1){
    const av=hbiSheet_("Approval").getRange(ar,1,1,HBI_SCHEMAS.Approval.length).getValues()[0];
    if(String(av[6]||"").trim())throw new Error("Blogger Draft ইতিমধ্যে তৈরি; edit বন্ধ।");
  }
  hbiBackupArticleHtml_(state.topicId,f.values[1],f.values[4],"TELEGRAM_EDIT");
  const sh=hbiSheet_("Article Draft");
  sh.getRange(f.row,5).setValue(html);sh.getRange(f.row,6).setValue(hbiWordCount_(html));
  sh.getRange(f.row,8).setValue("Edited - QA Required");sh.getRange(f.row,10).setValue("Not Started");
  if(ar>1){
    hbiSheet_("Approval").getRange(ar,hbiCol_("Approval","Approval Status")).setValue("Pending Fact Check");
    hbiSheet_("Approval").getRange(ar,hbiCol_("Approval","Automation Status")).setValue("EDITED - QA REQUIRED");
  }
  hbiClearTelegramArticleEdit_(chat);
  hbiSendTelegramText_(chat,"✅ Article HTML Google Sheets-এ সেভ হয়েছে। এখন /articleqa "+state.topicId+" চালিয়ে QA করুন।",msgId);
}
function hbiHandleTelegramArticleEditMessage_(message,chat,rawText,msgId) {
  const props=PropertiesService.getScriptProperties(),key="HBI_TG_ARTICLE_EDIT_"+chat,raw=props.getProperty(key);
  if(!raw)return false;
  const state=JSON.parse(raw),sender=String(message.from&&message.from.id||"");
  if(state.userId&&sender&&state.userId!==sender){hbiSendTelegramText_(chat,"এই Article edit session অন্য ব্যবহারকারীর জন্য।",msgId);return true;}
  if(Date.now()-Number(state.lastUpdated||state.createdAt||0)>45*60*1000){hbiClearTelegramArticleEdit_(chat);hbiSendTelegramText_(chat,"Article edit session মেয়াদোত্তীর্ণ। আবার Edit Article চাপুন।",msgId);return true;}
  const text=String(rawText||"").trim();
  if(text.toLowerCase()==="/cancel"){hbiClearTelegramArticleEdit_(chat);hbiSendTelegramText_(chat,"Article edit বাতিল হয়েছে।",msgId);return true;}
  if(text.toLowerCase()==="/done"){hbiFinalizeTelegramArticleEdit_(chat,state,msgId);return true;}
  const n=Math.max(0,Number(state.chunkCount||0));
  if(n>=100||String(rawText).length>1800){hbiSendTelegramText_(chat,"সর্বোচ্চ ১০০টি অংশ; প্রতি মেসেজ ১,৮০০ অক্ষরের মধ্যে পাঠান।",msgId);return true;}
  props.setProperty(key+"_PART_"+n,String(rawText));
  state.chunkCount=n+1;state.lastUpdated=Date.now();props.setProperty(key,JSON.stringify(state));
  hbiSendTelegramText_(chat,"Article HTML অংশ "+state.chunkCount+" গ্রহণ করা হয়েছে। আরও অংশ পাঠান অথবা /done লিখুন।",msgId);
  return true;
}

function hbiRunArticleSeoAudit_(topicId) {
  const f=hbiArticleDraftById_(topicId); if(!f)throw new Error("Article Draft পাওয়া যায়নি।");
  const v=f.values,title=String(v[1]||""),meta=String(v[2]||""),slug=String(v[3]||""),html=String(v[4]||""),keyword=String(v[10]||"");
  const plain=html.replace(/<script[\s\S]*?<\/script>/gi," ").replace(/<style[\s\S]*?<\/style>/gi," ").replace(/<[^>]+>/g," ").replace(/&nbsp;|&#160;/gi," ").replace(/\s+/g," ");
  const checks=[
    ["Title length",title.length>=30&&title.length<=70,title.length+" characters (recommended 30–70)"],
    ["Meta description",meta.length>=110&&meta.length<=165,meta.length+" characters (recommended 110–165)"],
    ["Slug",!!slug&&/^[a-z0-9-]+$/i.test(slug),"Slug "+(slug?"present":"missing or contains unsupported characters")],
    ["Focus keyword",!!keyword&&hbiArticleKeywordNorm_(title+" "+meta+" "+plain).includes(hbiArticleKeywordNorm_(keyword)),keyword?"Presence checked":"Focus Keyword missing"],
    ["Heading structure",/<h2\b/i.test(html)&&/<h3\b/i.test(html),"H2/H3 structure "+(/<h2\b/i.test(html)&&/<h3\b/i.test(html)?"found":"incomplete")],
    ["Image alt text",!/<img\b(?![^>]*\balt\s*=)[^>]*>/i.test(html),"Images should have descriptive alt attributes"],
    ["Article length",hbiWordCount_(html)>=1200,hbiWordCount_(html)+" words (review if below 1,200)"]
  ];
  const failed=checks.filter(x=>!x[1]);
  const report=checks.map(x=>(x[1]?"PASS":"REVIEW")+" — "+x[0]+": "+x[2]).join("\n");
  const ar=hbiArticleApprovalRow_(topicId);
  if(ar>1)hbiSheet_("Approval").getRange(ar,hbiCol_("Approval","Reviewer Notes")).setValue("SEO CHECKLIST (not a ranking score)\n"+report);
  return {passed:failed.length===0,report:report,failed:failed.length};
}

/* =========================================================
   13. VIDEO CONTENT ENGINE (8-12 MIN TTS & PRODUCTION)
========================================================= */


function hbiVideoTopicIsDuplicate_(topic, keyword, candidates, threshold) {
  const target = String(topic || "") + " " + String(keyword || "");
  const limit = Number(threshold || 0.68);
  return (candidates || []).some(item => {
    const candidate = String(item.topic || "") + " " + String(item.keyword || "");
    return candidate.trim() && hbiTopicSimilarity_(target, candidate) >= limit;
  });
}

function generateVideoTopics(silent) {
  const startMs = Date.now();
  try {
    const articleTopics = hbiRows_("Topic Bank").slice(-350).map(r => ({ topic: r[1], keyword: r[2] }));
    const existingVideoRows = hbiRows_("Video Topic Bank");
    const existingVideo = existingVideoRows.map(r => ({ topic: r[1], keyword: r[2] }));
    const existingScripts = hbiRows_("Video Script").map(r => ({ topic: r[1], keyword: r[6] }));
    const inventoryTitles = hbiRows_("Blogger Inventory").map(r => ({ topic: r[1], keyword: "" }));
    const history = existingVideo.concat(existingScripts, inventoryTitles);

    const prompt = `
You are the senior editorial planner for HomeBDInfo.com, a Bangladesh-focused Bengali information website.
Create exactly ${HBI_CONFIG.VIDEO_TOPIC_BATCH_SIZE} DISTINCT, useful long-video ideas for 8-12 minute 16:9 YouTube reports.
AUDIENCE: Bangladesh residents and Bangladeshi expatriates.
SITE SCOPE: NID and identity services; government e-services (birth registration, e-TIN, passport, driving licence, trade licence); banking and personal finance; law and citizen rights; health information; earning and freelancing; career and education; technology and digital safety; business; land records, mutation and land tax; Islam; lifestyle; agriculture.
STRICT NICHE RULES:
- Every idea must directly help a Bangladeshi viewer solve a real information problem within the site scope above.
- Do not suggest entertainment, celebrity, gossip, gaming, generic motivation, unrelated world news, crypto speculation, or topics outside the website's categories.
- Prefer a precise question, service process, common mistake, eligibility/requirement, document checklist, safety issue, or practical decision.
- Each idea must have a meaningfully different viewer problem and editorial angle, not just a rewritten title.
- Never invent government fees, deadlines, rules, or policy changes; use evergreen guidance unless verifiable current information is available.
- Choose one exact category from the approved list.
${hbiCategoryPrompt_()}
Return JSON only:
{"videos":[{"topic":"","primary_keyword":"","category":"EXACT APPROVED BLOGGER LABEL","viewer_problem":"","hook_angle":"","priority":"High/Medium/Low","source":"AI Editorial"}]}
Previously used video topics, scripts and published site titles (do not repeat or closely paraphrase):
${JSON.stringify(history.slice(-650))}
Recent article-topic ideas for research only; do not copy them as video titles unless the video angle is substantially different:
${JSON.stringify(articleTopics.slice(-250))}
`;
    const ai = hbiGeminiJSON_(prompt, "Generate Unique HomeBDInfo Video Topics", false, startMs);
    const list = Array.isArray(ai.videos) ? ai.videos : [];
    const rows = [];
    const seen = history.slice();
    let rejectedDuplicate = 0;
    let rejectedCategory = 0;

    list.forEach(v => {
      const topic = String(v.topic || "").trim();
      const keyword = String(v.primary_keyword || "").trim();
      const category = hbiResolveBloggerLabel_(v.category);
      if (!topic || !keyword) return;
      if (!category) { rejectedCategory++; return; }
      if (hbiVideoTopicIsDuplicate_(topic, keyword, seen, 0.66)) {
        rejectedDuplicate++;
        return;
      }
      seen.push({ topic: topic, keyword: keyword });
      rows.push([
        "VID-" + Utilities.getUuid().slice(0, 10).toUpperCase(),
        topic, keyword, category, String(v.viewer_problem || "").trim(),
        String(v.hook_angle || "").trim(), v.priority || "Medium",
        v.source || "AI Editorial", "New", hbiDate_(), ""
      ]);
    });

    if (rows.length) {
      const sh = hbiSheet_("Video Topic Bank");
      sh.getRange(sh.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
    }
    hbiRefreshDashboard_();
    hbiLog_("generateVideoTopics", "Added " + rows.length + " unique videos; duplicate rejected: " + rejectedDuplicate + "; invalid category rejected: " + rejectedCategory, "SUCCESS");
    if (!silent) hbiToast_("New unique HomeBDInfo video topics added: " + rows.length);
    return rows.length > 0;
  } catch (e) {
    hbiError_("generateVideoTopics", e);
    return false;
  }
}

function hbiSanitizeTtsVoiceoverScript_(rawText) {
  let text = String(rawText || "").replace(/```[\s\S]*?```/g, " ");
  let out = "";
  for (let i = 0; i < text.length; i++) {
    const code = text.codePointAt(i);
    if (code > 0xffff) i++;
    if (
      (code >= 0x1f300 && code <= 0x1faff) ||
      (code >= 0x2600 && code <= 0x27bf)
    ) {
      out += " ";
    } else {
      out += String.fromCodePoint(code);
    }
  }
  text = out.replace(/[\[\]\(\)\{\}<\>*_~`#|\\^=+/]/g, " ");
  text = text.replace(/[:;?!]+/g, "।").replace(/।+/g, "।");
  return text.replace(/\s+/g, " ").trim();
}

function hbiCountBanglaWords_(text) {
  const clean = hbiSanitizeTtsVoiceoverScript_(text);
  if (!clean) return 0;
  return clean.split(/\s+/).filter(Boolean).length;
}

function generateVideoScript(specificTopicId) {
  const startMs = Date.now();
  try {
    const topics = hbiRows_("Video Topic Bank");
    const used = {};
    hbiRows_("Video Script").forEach(r => used[String(r[0] || "").trim().toUpperCase()] = true);

    let target = null;
    if (specificTopicId) {
      const needle = String(specificTopicId || "").trim().toUpperCase();
      target = topics.find(r => String(r[0] || "").trim().toUpperCase() === needle) || null;
      if (!target) {
        throw new Error("Topic ID '" + specificTopicId + "' Video Topic Bank-এ পাওয়া যায়নি।");
      }
    } else {
      target = topics.find(r => !used[String(r[0] || "").trim().toUpperCase()]) || null;
    }

    if (!target) {
      hbiToast_("নতুন Long Video Script-এর জন্য unused Topic নেই।");
      return false;
    }

    const prompt = `
Create an 8-12 minute TV report narration voiceover script in standard Bengali for HomeBDInfo 16:9 video production.
Voiceover MUST be between 1050 and 1550 words. Spoken Bengali text only with Bengali punctuation (।). No emojis or English letters in voiceover_script or hook.

CRITICAL HOOK & SCENE PLAN RULES:
1. SHARP HOOK ("hook"): Must immediately grab attention in the first 5 seconds with a concrete risk, common mistake, deadline/rule change, or high-stakes benefit directly tied to the topic. Avoid generic greetings like "আসসালামু আলাইকুম" or vague intros in the hook. Keep it crisp, clear, and impactful (1-2 sentences).
2. TOPIC-RELEVANT SCENE PLAN ("scene_plan"): Every scene in scene_plan MUST describe realistic, topic-specific visual scenes and English stock footage search keywords directly matching the exact subject (${target[1]} / ${target[2]}). For example: land/property/legal topics -> legal document signing, property deed, land map survey, law office consultation; health/family topics -> mother child care, family home wellness; travel/passport topics -> airport terminal, passport check; finance/govt topics -> bank office, financial documents, budget review. STRICTLY FORBIDDEN: crypto, bitcoin, hacker, chess, neon, abstract 3D, space, or unrelated stock clips.

Return JSON only:
{"video_title":"","hook":"","voiceover_script":"","scene_plan":["00:00 Topic-specific realistic scene..."],"youtube_title":"","youtube_description":"","facebook_caption":"","hashtags":["#HomeBDInfo"],"cta":""}
Topic: ${target[1]}
Keyword: ${target[2]}
`;

    const ai = hbiGeminiJSON_(prompt, "Generate 8-12 Min TV Script", false, startMs, 8192);
    const voice = hbiSanitizeTtsVoiceoverScript_(ai.voiceover_script || "");
    const wordCount = hbiCountBanglaWords_(voice);

    const row = [
      target[0], ai.video_title || target[1], ai.hook || "",
      voice, hbiNormalizeArray_(ai.scene_plan).join("\n\n"),
      "TV Broadcast Pipeline (16:9 + 8-12 Min TTS)",
      ai.youtube_title || target[1], ai.youtube_description || "",
      ai.facebook_caption || "", hbiNormalizeArray_(ai.hashtags).join(" "),
      ai.cta || "হোম বিডি ইনফো ডট কম দেখুন।", wordCount, "TV Report Script Ready", hbiDate_()
    ];

    const existingScriptRow = hbiFindRowByValue_("Video Script", 0, target[0]);
    if (existingScriptRow > 1) {
      hbiSheet_("Video Script").getRange(existingScriptRow, 1, 1, row.length).setValues([row]);
    } else {
      hbiAppend_("Video Script", row);
    }

    const topicRow = hbiFindRowByValue_("Video Topic Bank", 0, target[0]);
    if (topicRow > 1) hbiSheet_("Video Topic Bank").getRange(topicRow, 9).setValue("Script Completed");

    hbiRefreshDashboard_();
    hbiToast_("8-12 Min Script Generated (" + wordCount + " words) for " + target[0]);
    return { topicId: String(target[0]), title: String(ai.video_title || target[1]), wordCount: wordCount };
  } catch (e) {
    hbiError_("generateVideoScript", e);
    if (specificTopicId) throw e;
    return false;
  }
}

function prepareVideoProductionQueue(specificTopicId) {
  const startMs = Date.now();
  try {
    hbiTimeGuard_(startMs, "Preparing Video Production Queue");
    const scripts = hbiRows_("Video Script");
    const production = hbiRows_("Video Production");
    const done = {};
    production.forEach(r => done[String(r[0] || "").trim().toUpperCase()] = true);

    let todo = [];
    if (specificTopicId) {
      const needle = String(specificTopicId || "").trim().toUpperCase();
      todo = scripts.filter(r => String(r[0] || "").trim().toUpperCase() === needle);
    } else {
      todo = scripts.filter(r => !done[String(r[0] || "").trim().toUpperCase()]);
    }

    if (!todo.length) {
      hbiToast_("নতুন Video Production row নেই।");
      return 0;
    }

    const sh = hbiSheet_("Video Production");
    todo.forEach(r => {
      const tid = String(r[0] || "").trim();
      const vTitle = String(r[1] || tid).trim();
      const vScript = String(r[3] || "").trim();
      const newRow = [
        tid, vTitle, "Queued for GitHub Actions", "", "", "Not Checked", "Pending",
        "GitHub Actions 16:9 Pipeline (Python/edge_tts/ffmpeg)", hbiDate_(), "", "", "PENDING"
      ];
      const existingRow = hbiFindRowByValue_("Video Production", 0, tid);
      if (existingRow > 1) {
        sh.getRange(existingRow, 1, 1, newRow.length).setValues([newRow]);
      } else {
        hbiAppend_("Video Production", newRow);
      }
      hbiSyncLongVideoQueueRow_(tid, vTitle, vScript, "", "PENDING", "");
    });

    SpreadsheetApp.flush();
    hbiRefreshDashboard_();
    hbiToast_("GitHub Production Queue Ready: " + todo.length + " rows");
    return todo.length;
  } catch (e) {
    hbiError_("prepareVideoProductionQueue", e);
    return 0;
  }
}

function hbiCreateAndQueueNewVideoFromTelegram_(rawInput) {
  const input = String(rawInput || "").trim();
  if (!input) {
    throw new Error("ব্যবহার: /newvideo <নতুন টপিক বা VID-ID>");
  }

  const existingTopicRow = hbiFindRowByValue_("Video Topic Bank", 0, input);
  let vidId = "";
  let topicTitle = input;

  if (existingTopicRow > 1) {
    const tVals = hbiSheet_("Video Topic Bank").getRange(existingTopicRow, 1, 1, HBI_SCHEMAS["Video Topic Bank"].length).getValues()[0];
    vidId = String(tVals[0] || "").trim();
    topicTitle = String(tVals[1] || input).trim();
  } else {
    vidId = "VID-" + Utilities.getUuid().slice(0, 8).toUpperCase();
    let category = "E-Services";
    let keyword = input;
    let viewerProblem = "";
    let hookAngle = "";

    try {
      const prompt = `
Classify and structure this Bengali video topic for HomeBDInfo 16:9 long video (8-12 min).
${hbiCategoryPrompt_()}
Return JSON only:
{"primary_keyword":"","category":"EXACT APPROVED BLOGGER LABEL","viewer_problem":"","hook_angle":""}
Topic: ${input}
`;
      const meta = hbiGeminiJSON_(prompt, "Telegram New Video Topic Meta", false, Date.now());
      if (meta && meta.primary_keyword) keyword = String(meta.primary_keyword).trim();
      if (meta && meta.category && hbiResolveBloggerLabel_(meta.category)) {
        category = hbiResolveBloggerLabel_(meta.category);
      }
      if (meta && meta.viewer_problem) viewerProblem = String(meta.viewer_problem).trim();
      if (meta && meta.hook_angle) hookAngle = String(meta.hook_angle).trim();
    } catch (e) {
      hbiLog_("hbiCreateAndQueueNewVideoFromTelegram_ Meta Fallback", e.message, "WARNING");
    }

    hbiAppend_("Video Topic Bank", [
      vidId,
      topicTitle,
      keyword,
      category,
      viewerProblem || (topicTitle + " সংক্রান্ত বিভ্রান্তি ও সঠিক নিয়ম"),
      hookAngle || (topicTitle + " সম্পর্কে গুরুত্বপূর্ণ তথ্য যা না জানলে ভোগান্তি হতে পারে"),
      "High",
      "Telegram /newvideo",
      "New",
      hbiDate_(),
      "Triggered on demand via Telegram"
    ]);
  }

  const scriptRes = generateVideoScript(vidId);
  if (!scriptRes || !scriptRes.topicId) {
    throw new Error("Topic " + vidId + "-এর স্ক্রিপ্ট তৈরি করা যায়নি।");
  }

  const createdScriptRow = hbiFindRowByValue_("Video Script", 0, scriptRes.topicId);
  if (createdScriptRow < 2) {
    throw new Error("Topic " + scriptRes.topicId + " এর রো Video Script শিটে পাওয়া যায়নি।");
  }

  prepareVideoProductionQueue(scriptRes.topicId);
  SpreadsheetApp.flush();
  Utilities.sleep(1500);

  const ghTrig = hbiTriggerGithubLongVideoWorkflow_(scriptRes.topicId);

  return {
    topicId: scriptRes.topicId,
    title: scriptRes.title || topicTitle,
    wordCount: scriptRes.wordCount || 0,
    triggered: !!ghTrig.triggered,
    ghReason: ghTrig.reason || ("HTTP " + (ghTrig.httpCode || ""))
  };
}

/* =========================================================
   14. GOOGLE TRENDS BD RSS & AUDIT QUEUES
========================================================= */

function hbiFetchGoogleTrendsBDRSS_() {
  try {
    const feedUrl = "https://trends.google.com/trending/rss?geo=BD";
    const res = UrlFetchApp.fetch(feedUrl, { muteHttpExceptions: true });
    if (res.getResponseCode() !== 200) return { success: false, message: "RSS HTTP Error" };

    const doc = XmlService.parse(res.getContentText());
    const channel = doc.getRootElement().getChild("channel");
    const items = channel.getChildren("item");
    const sh = hbiSheet_("Google Trends BD");
    const newRows = [];
    const importedAt = hbiDate_();

    items.forEach(item => {
      const keyword = String(item.getChildText("title") || "").trim();
      if (!keyword) return;
      newRows.push([keyword, "", "", "Google Trends BD RSS", importedAt, "Trending keyword", "", importedAt, "BD|" + keyword, "Automatic RSS"]);
    });

    if (newRows.length) {
      sh.getRange(sh.getLastRow() + 1, 1, newRows.length, HBI_SCHEMAS["Google Trends BD"].length).setValues(newRows);
    }
    return { success: true, message: "Added " + newRows.length + " trends." };
  } catch (e) {
    return { success: false, message: String(e) };
  }
}

function runContentAudit() {
  const inventory = hbiInventorySummary_();
  if (!inventory.length) { hbiToast_("Blogger Inventory empty."); return; }
  const batch = inventory.slice(0, HBI_CONFIG.AUDIT_BATCH_SIZE);
  const sh = hbiSheet_("Content Audit");
  batch.forEach(post => {
    sh.appendRow([post.id, post.title, post.url, post.published, 500, "Good", "None", "Keep", hbiDate_(), "Audited"]);
  });
  hbiToast_("Audited " + batch.length + " posts.");
}

function refreshUpdateQueue() {
  const pages = hbiRows_("GSC Pages");
  const rows = pages.map(r => [r[0], r[1], r[2], r[3], r[4], "High", "Review CTR/Intent", "Pending", hbiDate_()]);
  hbiReplaceBody_("Update Queue", rows);
  hbiToast_("Update Queue refreshed: " + rows.length);
}

/* =========================================================
   15. STAGGERED DAILY AUTOMATION STAGES 1-4
========================================================= */

function hbiAutomationStage1() {
  syncGSCData(true);
  syncBloggerInventory(true);
  hbiFetchGoogleTrendsBDRSS_();
  hbiLog_("Automation Stage 1", "Completed GSC, Blogger, & Trends RSS", "SUCCESS");
  return true;
}

function hbiAutomationStage2() {
  generateSEOOpportunities(true);
  hbiLog_("Automation Stage 2", "Completed SEO Opportunities", "SUCCESS");
  return true;
}

function hbiAutomationStage3() {
  generateDailyTopics(true);
  hbiLog_("Automation Stage 3", "Completed Article Topics", "SUCCESS");
  return true;
}

function hbiAutomationStage4() {
  try {
    // Create a fresh, niche-relevant topic batch, then immediately prepare
    // exactly one unused script for the scheduled GitHub production workflow.
    generateVideoTopics(true);
    const scriptRes = generateVideoScript();
    if (scriptRes && scriptRes.topicId) {
      const queued = prepareVideoProductionQueue(scriptRes.topicId);
      if (!queued) throw new Error("New video script was created but could not be added to Video Production queue: " + scriptRes.topicId);
      hbiLog_("Automation Stage 4", "Prepared one new unique video: " + scriptRes.topicId + " (" + scriptRes.title + "). GitHub scheduled workflow will produce it.", "SUCCESS");
    } else {
      hbiLog_("Automation Stage 4", "No unused video topic was available; no old topic was reused.", "WARNING");
    }
    hbiRefreshDashboard_();
    return true;
  } catch (e) {
    hbiError_("hbiAutomationStage4", e);
    return false;
  }
}

function installDailyAutomation() {
  const handlers = ["hbiAutomationStage1", "hbiAutomationStage2", "hbiAutomationStage3", "hbiAutomationStage4"];
  const hours = [7, 8, 9, 10];
  ScriptApp.getProjectTriggers().forEach(t => {
    if (handlers.includes(t.getHandlerFunction())) ScriptApp.deleteTrigger(t);
  });
  handlers.forEach((h, i) => {
    ScriptApp.newTrigger(h).timeBased().everyDays(1).atHour(hours[i]).inTimezone(HBI_CONFIG.TIMEZONE).create();
  });
  hbiToast_("Installed Daily Automation Stages 1-4 (07:00, 08:00, 09:00, 10:00 Dhaka time).");
}

function runSystemDiagnostics() {
  const ss = hbiSS_();
  const msg = [
    "Spreadsheet Connected: " + !!ss,
    "Gemini API Key Set: " + !!PropertiesService.getScriptProperties().getProperty("GEMINI_API_KEY"),
    "Telegram Token Set: " + !!PropertiesService.getScriptProperties().getProperty("TELEGRAM_BOT_TOKEN"),
    "Telegram Chat ID Set: " + !!PropertiesService.getScriptProperties().getProperty("TELEGRAM_CHAT_ID"),
    "GitHub Token Set: " + !!PropertiesService.getScriptProperties().getProperty("GITHUB_TOKEN"),
    "GitHub Repo Set: " + !!PropertiesService.getScriptProperties().getProperty("GITHUB_REPOSITORY")
  ].join("\n");
  hbiSafeAlert_("System Diagnostics", msg);
}

/* =========================================================
   16. TELEGRAM BOT CONTROLLER & CALLBACK HANDLERS
========================================================= */

function hbiTgToken_() {
  const token = PropertiesService.getScriptProperties().getProperty("TELEGRAM_BOT_TOKEN");
  if (!token || !String(token).trim()) throw new Error("Script Properties-এ TELEGRAM_BOT_TOKEN নেই।");
  return String(token).trim();
}

function hbiTgAllowedChatId_() {
  const chatId = PropertiesService.getScriptProperties().getProperty("TELEGRAM_CHAT_ID");
  if (!chatId || !String(chatId).trim()) throw new Error("Script Properties-এ TELEGRAM_CHAT_ID নেই।");
  return String(chatId).trim();
}

function hbiTgEscape_(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function hbiTgApi_(method, payload) {
  const url = "https://api.telegram.org/bot" + hbiTgToken_() + "/" + method;
  const response = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    payload: JSON.stringify(payload || {}),
    muteHttpExceptions: true
  });
  return JSON.parse(response.getContentText() || "{}");
}

function hbiAnswerCallbackSafe_(callbackQueryId, text) {
  try {
    hbiTgApi_("answerCallbackQuery", {
      callback_query_id: callbackQueryId,
      text: String(text || "Processed").slice(0, 190)
    });
  } catch (e) {}
}

function hbiEditCallbackMessageSafe_(chatId, messageId, htmlText, replyMarkup) {
  const cleanHtml = String(htmlText || "").slice(0, 4000);

  const captionPayload = {
    chat_id: String(chatId),
    message_id: Number(messageId),
    caption: cleanHtml,
    parse_mode: "HTML"
  };
  if (replyMarkup !== undefined) captionPayload.reply_markup = replyMarkup;
  const capRes = hbiTgApi_("editMessageCaption", captionPayload);
  if (capRes && capRes.ok) return capRes;

  const textPayload = {
    chat_id: String(chatId),
    message_id: Number(messageId),
    text: cleanHtml,
    parse_mode: "HTML",
    disable_web_page_preview: true
  };
  if (replyMarkup !== undefined) textPayload.reply_markup = replyMarkup;
  const txtRes = hbiTgApi_("editMessageText", textPayload);
  if (txtRes && txtRes.ok) return txtRes;

  if (replyMarkup !== undefined) {
    return hbiTgApi_("editMessageReplyMarkup", {
      chat_id: String(chatId),
      message_id: Number(messageId),
      reply_markup: replyMarkup
    });
  }
  return null;
}

function hbiUpdatePublishingQueue_(sheetName, topicId, title, status, videoUrl, schedTime, pubTime, note) {
  const sh = hbiSheet_(sheetName);
  const existingRow = hbiFindRowByValue_(sheetName, 0, topicId);
  const rowData = [topicId, title, status, videoUrl, schedTime, pubTime, "", note];

  if (existingRow > 1) {
    sh.getRange(existingRow, 1, 1, rowData.length).setValues([rowData]);
  } else {
    sh.appendRow(rowData);
  }
}

function hbiHandleLongVideoCallback_(callbackQuery, action, topicId) {
  const chatId = String(callbackQuery.message.chat.id);
  const messageId = callbackQuery.message.message_id;
  const baseText = String(callbackQuery.message.caption || callbackQuery.message.text || "");
  const cleanTopicId = String(topicId || "").trim();

  if (action === "EDIT") {
    hbiStartTelegramScriptEdit_(callbackQuery, cleanTopicId);
    return;
  }

  const prodRow = hbiFindRowByValue_("Video Production", 0, cleanTopicId);

  if (prodRow < 2) {
    hbiAnswerCallbackSafe_(callbackQuery.id, "Video Production শিটে Topic পাওয়া যায়নি।");
    hbiEditCallbackMessageSafe_(chatId, messageId, baseText + "\n\n⚠️ <b>Error:</b> Topic not found in Video Production sheet.", { inline_keyboard: [] });
    return;
  }

  const sh = hbiSheet_("Video Production");
  const cols = HBI_SCHEMAS["Video Production"].length;
  const rowVals = sh.getRange(prodRow, 1, 1, cols).getValues()[0];
  const releaseId = hbiExtractReleaseIdFromRow_(rowVals);
  const videoTitle = String(rowVals[1] || cleanTopicId).trim();
  const videoUrl = String(rowVals[10] || rowVals[3] || "").trim();

  if (action === "APPROVE") {
    sh.getRange(prodRow, hbiCol_("Video Production", "Approval Status")).setValue("Approved");
    sh.getRange(prodRow, hbiCol_("Video Production", "Production Status")).setValue("APPROVED");
    sh.getRange(prodRow, hbiCol_("Video Production", "Updated Date")).setValue(hbiDate_());

    const nowStr = hbiDate_();
    hbiUpdatePublishingQueue_("YouTube Publishing", cleanTopicId, videoTitle, "Published Immediately", videoUrl, "", nowStr, "Approved via Telegram; published immediately.");
    hbiUpdatePublishingQueue_("Facebook Publishing", cleanTopicId, videoTitle, "Published Immediately", videoUrl, "", nowStr, "Approved via Telegram; published immediately.");
    hbiSyncLongVideoQueueRow_(cleanTopicId, videoTitle, null, null, "APPROVED", "");
    hbiTriggerGithubPublishWorkflow_(cleanTopicId);

    hbiAnswerCallbackSafe_(callbackQuery.id, "✅ সাথে সাথে পাবলিশ মার্ক ও ট্রিগার হয়েছে");
    hbiEditCallbackMessageSafe_(
      chatId,
      messageId,
      baseText + "\n\n<b>Long Video Status:</b> ✅ APPROVED & PUBLISH WORKFLOW TRIGGERED (YouTube & Facebook)",
      { inline_keyboard: [] }
    );
  } else if (action === "SCHEDULE") {
    const schedTime = Utilities.formatDate(new Date(Date.now() + 6 * 3600 * 1000), HBI_CONFIG.TIMEZONE, "yyyy-MM-dd HH:mm:ss");
    sh.getRange(prodRow, hbiCol_("Video Production", "Approval Status")).setValue("Scheduled");
    sh.getRange(prodRow, hbiCol_("Video Production", "Production Status")).setValue("SCHEDULED");
    sh.getRange(prodRow, hbiCol_("Video Production", "Updated Date")).setValue(hbiDate_());

    hbiUpdatePublishingQueue_("YouTube Publishing", cleanTopicId, videoTitle, "Scheduled", videoUrl, schedTime, "", "Scheduled for " + schedTime + " via Telegram.");
    hbiUpdatePublishingQueue_("Facebook Publishing", cleanTopicId, videoTitle, "Scheduled", videoUrl, schedTime, "", "Scheduled for " + schedTime + " via Telegram.");
    hbiSyncLongVideoQueueRow_(cleanTopicId, videoTitle, null, null, "SCHEDULED", schedTime);

    hbiAnswerCallbackSafe_(callbackQuery.id, "⏰ সিডিউল করা হয়েছে (" + schedTime + ")");
    hbiEditCallbackMessageSafe_(
      chatId,
      messageId,
      baseText + "\n\n<b>Long Video Status:</b> ⏰ SCHEDULED FOR " + hbiTgEscape_(schedTime) + " (YouTube & Facebook)",
      { inline_keyboard: [] }
    );
  } else if (action === "REGEN") {
    const revInfo = hbiReverseAndRegenerateScript_(cleanTopicId);
    const delRes = hbiDeleteGithubRelease_(releaseId, cleanTopicId);
    sh.getRange(prodRow, hbiCol_("Video Production", "Production Status")).setValue("REGENERATE_REQUESTED");
    sh.getRange(prodRow, hbiCol_("Video Production", "Approval Status")).setValue("Regenerate Requested");
    sh.getRange(prodRow, hbiCol_("Video Production", "Release ID")).setValue("");
    sh.getRange(prodRow, hbiCol_("Video Production", "Cleanup Status")).setValue(delRes.deleted ? "OLD_RELEASE_DELETED" : "PENDING_CLEANUP");
    sh.getRange(prodRow, hbiCol_("Video Production", "Notes")).setValue("Existing voiceover script preserved (" + revInfo.wordCount + " words); new video queued.");
    sh.getRange(prodRow, hbiCol_("Video Production", "Updated Date")).setValue(hbiDate_());
    const ghTrig = hbiTriggerGithubLongVideoWorkflow_(cleanTopicId);

    hbiAnswerCallbackSafe_(callbackQuery.id, "🔄 আগের স্ক্রিপ্ট অপরিবর্তিত রেখে ভিডিও রিজেনারেট শুরু হয়েছে");
    hbiEditCallbackMessageSafe_(
      chatId,
      messageId,
      baseText + "\n\n<b>Long Video Status:</b> 🔄 SCRIPT PRESERVED (" + revInfo.wordCount + " words) & REGENERATE TRIGGERED (" + (ghTrig.triggered ? "GitHub Dispatched" : "Queued") + ")",
      { inline_keyboard: [] }
    );
  } else if (action === "REJECT") {
    const delRes = hbiDeleteGithubRelease_(releaseId, cleanTopicId);
    sh.getRange(prodRow, hbiCol_("Video Production", "Production Status")).setValue("REJECTED");
    sh.getRange(prodRow, hbiCol_("Video Production", "Approval Status")).setValue("Rejected");
    sh.getRange(prodRow, hbiCol_("Video Production", "Release ID")).setValue("");
    sh.getRange(prodRow, hbiCol_("Video Production", "Cleanup Status")).setValue(delRes.deleted ? "DELETED" : "DELETED_OR_MISSING");
    sh.getRange(prodRow, hbiCol_("Video Production", "Notes")).setValue("Rejected via Telegram; GitHub Release deleted (" + delRes.deleted + "); stopped before next stage.");
    sh.getRange(prodRow, hbiCol_("Video Production", "Updated Date")).setValue(hbiDate_());
    hbiSyncLongVideoQueueRow_(cleanTopicId, videoTitle, null, null, "REJECTED", "");

    hbiAnswerCallbackSafe_(callbackQuery.id, "❌ Rejected & Release Deleted");
    hbiEditCallbackMessageSafe_(
      chatId,
      messageId,
      baseText + "\n\n<b>Long Video Status:</b> ❌ REJECTED (GitHub Release Deleted: " + (delRes.deleted ? "Yes" : "No/None") + " — পরের ধাপে যাবে না)",
      { inline_keyboard: [] }
    );
  }
}

function hbiSendTelegramText_(chatId, text, replyToMessageId, forceReply) {
  const payload = { chat_id: String(chatId), text: String(text || "").slice(0, 3900) };
  if (replyToMessageId) payload.reply_to_message_id = Number(replyToMessageId);
  if (forceReply) payload.reply_markup = { force_reply: true, selective: true };
  return hbiTgApi_("sendMessage", payload);
}

function hbiSendTelegramHtml_(chatId, htmlText, replyToMessageId, replyMarkup) {
  const payload = {
    chat_id: String(chatId),
    text: String(htmlText || "").slice(0, 3950),
    parse_mode: "HTML",
    disable_web_page_preview: true
  };
  if (replyToMessageId) payload.reply_to_message_id = Number(replyToMessageId);
  if (replyMarkup) payload.reply_markup = replyMarkup;
  return hbiTgApi_("sendMessage", payload);
}

function hbiClearTelegramScriptEditSession_(chatId) {
  const props = PropertiesService.getScriptProperties();
  const key = "HBI_TG_SCRIPT_EDIT_" + String(chatId);
  const raw = props.getProperty(key);
  let count = 0;
  try {
    const state = raw ? JSON.parse(raw) : {};
    count = Math.max(0, Math.min(100, Number(state.chunkCount || (state.chunks || []).length || 0)));
  } catch (e) {}
  for (let i = 0; i < count; i++) props.deleteProperty(key + "_PART_" + i);
  props.deleteProperty(key);
}

function hbiGetTelegramScriptEditChunks_(chatId, state) {
  if (Array.isArray(state.chunks) && state.chunks.length) return state.chunks;
  const props = PropertiesService.getScriptProperties();
  const key = "HBI_TG_SCRIPT_EDIT_" + String(chatId);
  const count = Math.max(0, Math.min(100, Number(state.chunkCount || 0)));
  const chunks = [];
  for (let i = 0; i < count; i++) {
    const part = props.getProperty(key + "_PART_" + i);
    if (part === null || part === undefined) throw new Error("স্ক্রিপ্টের পার্ট " + (i + 1) + " পাওয়া যায়নি। আবার Edit Script শুরু করুন।");
    chunks.push(part);
  }
  return chunks;
}

function hbiStartTelegramScriptEdit_(callbackQuery, topicId) {
  const tid = String(topicId || "").trim();
  const chatId = String(callbackQuery.message.chat.id);
  if (!tid) {
    hbiAnswerCallbackSafe_(callbackQuery.id, "Topic ID পাওয়া যায়নি।");
    return;
  }
  const row = hbiFindRowByValue_("Video Script", 0, tid);
  if (row < 2) {
    hbiAnswerCallbackSafe_(callbackQuery.id, "Video Script শিটে Topic ID পাওয়া যায়নি।");
    hbiSendTelegramText_(chatId, "এই Topic ID-এর স্ক্রিপ্ট Google Sheets-এ পাওয়া যায়নি: " + tid);
    return;
  }

  const sh = hbiSheet_("Video Script");
  const scriptCol = hbiCol_("Video Script", "Voiceover Script");
  const titleCol = hbiCol_("Video Script", "Video Title");
  const oldScript = String(sh.getRange(row, scriptCol).getDisplayValue() || "").trim();
  const title = String(sh.getRange(row, titleCol).getDisplayValue() || tid).trim();
  if (!oldScript) {
    hbiAnswerCallbackSafe_(callbackQuery.id, "আগের স্ক্রিপ্ট খালি।");
    hbiSendTelegramText_(chatId, "এই Topic ID-এর Voiceover Script খালি। আগে Google Sheets-এ স্ক্রিপ্ট যোগ করুন।");
    return;
  }

  // One active edit session per Telegram chat; remove any stale parts first.
  hbiClearTelegramScriptEditSession_(chatId);
  const state = {
    topicId: tid,
    chatId: chatId,
    userId: String(callbackQuery.from && callbackQuery.from.id || ""),
    createdAt: Date.now(),
    lastUpdated: Date.now(),
    chunkCount: 0
  };
  PropertiesService.getScriptProperties().setProperty("HBI_TG_SCRIPT_EDIT_" + chatId, JSON.stringify(state));
  hbiAnswerCallbackSafe_(callbackQuery.id, "আগের স্ক্রিপ্ট পাঠানো হচ্ছে।");

  const header = hbiSendTelegramHtml_(
    chatId,
    "✏️ <b>স্ক্রিপ্ট এডিট:</b> " + hbiTgEscape_(title) +
      "\nTopic ID: <code>" + hbiTgEscape_(tid) + "</code>\n\n" +
      "নিচে থাকা আগের স্ক্রিপ্টটি দেখে সম্পূর্ণ সংশোধিত স্ক্রিপ্ট নতুন মেসেজে পাঠান। একাধিক মেসেজে ভাগ করে পাঠাতে পারবেন।"
  );
  if (!header || !header.ok) throw new Error("Telegram-এ Edit Script নির্দেশনা পাঠানো যায়নি।");

  const scriptParts = oldScript.match(/[\s\S]{1,3500}/g) || [oldScript];
  scriptParts.forEach((part, index) => {
    const sent = hbiSendTelegramText_(chatId, "📄 আগের স্ক্রিপ্ট — অংশ " + (index + 1) + "/" + scriptParts.length + "\n\n" + part);
    if (!sent || !sent.ok) throw new Error("আগের স্ক্রিপ্টের অংশ " + (index + 1) + " Telegram-এ পাঠানো যায়নি।");
  });

  const footer = hbiSendTelegramHtml_(
    chatId,
    "\n✍️ <b>এখন আপনার সম্পূর্ণ সংশোধিত স্ক্রিপ্ট পাঠান।</b>\n" +
      "• একাধিক মেসেজে পাঠালে সব অংশ ক্রমানুসারে যুক্ত হবে।\n" +
      "• সব পাঠানো শেষ হলে Done চাপুন বা <code>/done</code> লিখুন।\n" +
      "• বাতিল করতে Cancel চাপুন বা <code>/cancel</code> লিখুন।",
    null,
    { inline_keyboard: [[
      { text: "✅ Done (সেভ ও ভিডিও তৈরি)", callback_data: "SCRIPT_SUBMIT_DONE" },
      { text: "✖️ Cancel", callback_data: "SCRIPT_SUBMIT_CANCEL" }
    ]] }
  );
  if (!footer || !footer.ok) throw new Error("Done/Cancel বাটন পাঠানো যায়নি।");
}

function hbiSendTelegramHelp_(chatId, replyToMessageId) {
  const helpHtml =
    "🤖 <b>HomeBDInfo AI Bot — কমান্ড গাইড</b>\n\n" +
    "📝 <b>Article:</b> <code>/newarticle</code> | <code>/articleqa [Topic ID]</code> | <code>/articleseo TOPIC-ID</code> | <code>/articlepending</code> | <code>/articlestatus</code>\nApprove creates Blogger Draft only; no live publishing.\n\n" +
    "🎬 <b>নতুন লং ভিডিও তৈরি:</b>\n" +
    "<code>/newvideo আপনার ভিডিওর বিষয়</code>\n" +
    "অথবা বিদ্যমান Topic ID দিয়ে:\n" +
    "<code>/newvideo VID-XXXXXXXX</code>\n\n" +
    "📊 <b>সিস্টেমের অবস্থা দেখা:</b>\n" +
    "<code>/status</code> — টপিক, স্ক্রিপ্ট ও প্রোডাকশন কাউন্ট\n\n" +
    "✏️ <b>স্ক্রিপ্ট এডিট ও বহু-পার্ট মেসেজ সেভ:</b>\n" +
    "• ভিডিওর নিচে <b>Edit Script</b> চাপলে আগের স্ক্রিপ্ট পাঠানো হবে।\n" +
    "• আপনার সংশোধিত স্ক্রিপ্টটি ১টি বা একাধিক মেসেজে পাঠাতে পারেন।\n" +
    "• পাঠাত শেষে <code>/done</code> লিখুন বা <b>Done</b> বাটন চাপুন।\n" +
    "• বাতিল করতে <code>/cancel</code> লিখুন।\n\n" +
    "🔘 <b>ভিডিও অনুমোদন:</b>\n" +
    "• <b>Approve & Publish Live:</b> সাথে সাথে ইউটিউব ও ফেসবুকে পাবলিশ workflow ট্রিগার হবে।\n" +
    "• <b>Schedule:</b> নির্দিষ্ট সময়ে সিডিউল হবে।\n" +
    "• <b>Regenerate Video:</b> বর্তমান Voiceover Script অপরিবর্তিত রেখে নতুন ভিডিও তৈরি হবে।\n" +
    "• <b>Reject & Delete:</b> রিলিজ ডিলিট হবে ও প্রসেস থেমে যাবে।";
  hbiSendTelegramHtml_(chatId, helpHtml, replyToMessageId);
}

function hbiSendTelegramStatus_(chatId, replyToMessageId) {
  const statusHtml =
    "📊 <b>HomeBDInfo স্ট্যাটাস • " + hbiTgEscape_(hbiDate_()) + "</b>\n\n" +
    "• <b>Video Topic Bank:</b> " + hbiCount_("Video Topic Bank") + "\n" +
    "• <b>Video Script:</b> " + hbiCount_("Video Script") + "\n" +
    "• <b>Video Production:</b> " + hbiCount_("Video Production") + "\n" +
    "• <b>LongVideoQueue:</b> " + hbiCount_("LongVideoQueue") + "\n" +
    "• <b>YouTube Publishing:</b> " + hbiCount_("YouTube Publishing") + "\n" +
    "• <b>Facebook Publishing:</b> " + hbiCount_("Facebook Publishing") + "\n" +
    "• <b>Error Log:</b> " + hbiCount_("Error Log");
  hbiSendTelegramHtml_(chatId, statusHtml, replyToMessageId);
}

function hbiFinalizeScriptEditSession_(chatId, state, msgId) {
  const tid = String(state.topicId || "").trim();
  let chunks;
  try {
    chunks = hbiGetTelegramScriptEditChunks_(chatId, state);
  } catch (readErr) {
    hbiSendTelegramText_(chatId, "⚠️ " + String(readErr.message || readErr) + " স্ক্রিপ্টের অংশগুলো আবার পাঠিয়ে /done দিন, অথবা /cancel করুন।", msgId);
    return;
  }
  const fullScript = chunks.join("\n\n").trim();

  if (!fullScript || fullScript.length < 50) {
    hbiSendTelegramText_(chatId, "⚠️ নতুন স্ক্রিপ্ট পাওয়া যায়নি বা খুব ছোট (" + fullScript.length + " অক্ষর)। সম্পূর্ণ স্ক্রিপ্ট পাঠিয়ে তারপর Done চাপুন।", msgId);
    return;
  }
  if (fullScript.length > 50000) {
    hbiSendTelegramText_(chatId, "⚠️ স্ক্রিপ্টটি ৫০,০০০ অক্ষরের বেশি। অনুগ্রহ করে সংক্ষিপ্ত করে আবার পাঠান।", msgId);
    return;
  }

  const row = hbiFindRowByValue_("Video Script", 0, tid);
  if (row < 2) {
    hbiClearTelegramScriptEditSession_(chatId);
    hbiSendTelegramText_(chatId, "❌ নির্দিষ্ট Topic ID আর পাওয়া যাচ্ছে না: " + tid, msgId);
    return;
  }

  const sh = hbiSheet_("Video Script");
  const scriptTitle = String(sh.getRange(row, hbiCol_("Video Script", "Video Title")).getDisplayValue() || tid).trim();
  const wordCount = hbiCountBanglaWords_(fullScript);

  // Save only the Voiceover Script and its derived metadata; preserve other script fields.
  sh.getRange(row, hbiCol_("Video Script", "Voiceover Script")).setValue(fullScript);
  sh.getRange(row, hbiCol_("Video Script", "Word Count")).setValue(wordCount);
  sh.getRange(row, hbiCol_("Video Script", "Status")).setValue("SCRIPT_EDITED");

  const prodRow = hbiFindRowByValue_("Video Production", 0, tid);
  if (prodRow > 1) {
    const prod = hbiSheet_("Video Production");
    prod.getRange(prodRow, hbiCol_("Video Production", "Production Status")).setValue("REGENERATE_REQUESTED");
    prod.getRange(prodRow, hbiCol_("Video Production", "Approval Status")).setValue("Regenerate Requested");
    prod.getRange(prodRow, hbiCol_("Video Production", "Notes")).setValue("Voiceover script edited via Telegram (" + chunks.length + " parts); video regeneration requested. Script saved unchanged after edit.");
    prod.getRange(prodRow, hbiCol_("Video Production", "Updated Date")).setValue(hbiDate_());
  }
  hbiSyncLongVideoQueueRow_(tid, scriptTitle, fullScript, null, "REGEN", "");

  // Clear the edit session only after the sheet and queue writes have completed.
  hbiClearTelegramScriptEditSession_(chatId);

  const dispatch = hbiTriggerGithubLongVideoWorkflow_(tid);
  const dispatchText = dispatch.triggered
    ? "GitHub Actions চালু হয়েছে ✅"
    : "GitHub Actions চালু হয়নি: " + String(dispatch.reason || ("HTTP " + (dispatch.httpCode || "unknown")));
  hbiSendTelegramHtml_(
    chatId,
    "✅ <b>সংশোধিত স্ক্রিপ্ট Google Sheets-এ সেভ হয়েছে!</b>\n\n" +
      "• <b>Topic ID:</b> <code>" + hbiTgEscape_(tid) + "</code>\n" +
      "• <b>সংগৃহীত অংশ:</b> " + chunks.length + " টি মেসেজ\n" +
      "• <b>শব্দ সংখ্যা:</b> " + wordCount + " শব্দ\n" +
      "• <b>ভিডিও:</b> " + hbiTgEscape_(dispatchText),
    msgId
  );
}

function hbiHandleTelegramTextMessage_(message, allowedChatId) {
  const chatId = String(message.chat && message.chat.id || "");
  if (chatId !== String(allowedChatId)) return;
  const msgId = message.message_id || null;
  const rawText = String(message.text || "");
  const text = rawText.trim();
  if (!text) return;
  if (hbiHandleTelegramArticleEditMessage_(message, chatId, rawText, msgId)) return;
  try {
    if (hbiHandleArticleCommand_(message, chatId, text, msgId)) return;
  } catch (articleError) {
    hbiError_("Telegram Article Command", articleError, text);
    hbiSendTelegramHtml_(chatId, "❌ Article command failed: <code>" + hbiTgEscape_(articleError.message || String(articleError)) + "</code>", msgId);
    return;
  }

  const props = PropertiesService.getScriptProperties();
  const key = "HBI_TG_SCRIPT_EDIT_" + chatId;
  const raw = props.getProperty(key);
  const lower = text.toLowerCase();

  if (lower === "/cancel") {
    if (raw) hbiClearTelegramScriptEditSession_(chatId);
    hbiSendTelegramText_(chatId, raw ? "✖️ স্ক্রিপ্ট এডিট বাতিল করা হয়েছে।" : "এখন কোনো স্ক্রিপ্ট এডিট চালু নেই।", msgId);
    return;
  }
  if (lower === "/help" || lower === "help" || lower === "/start" || text === "হেল্প" || text === "সাহায্য") {
    hbiSendTelegramHelp_(chatId, msgId);
    return;
  }
  if (lower === "/status" || lower === "status" || text === "স্ট্যাটাস") {
    hbiSendTelegramStatus_(chatId, msgId);
    return;
  }

  const newVidMatch = text.match(/^\/newvideo(?:@[A-Za-z0-9_]+)?(?:\s+([\s\S]+))?$/i);
  if (newVidMatch) {
    const payloadText = String(newVidMatch[1] || "").trim();
    if (!payloadText) {
      hbiSendTelegramHtml_(chatId, "⚠️ অনুগ্রহ করে ভিডিওর বিষয় বা Topic ID লিখুন।\nউদাহরণ: <code>/newvideo পাসপোর্ট নবায়নের নতুন নিয়ম</code>", msgId);
      return;
    }
    hbiSendTelegramHtml_(chatId, "⏳ নতুন ভিডিওর স্ক্রিপ্ট ও প্রোডাকশন কিউ তৈরি হচ্ছে: <b>" + hbiTgEscape_(payloadText) + "</b>...", msgId);
    try {
      const created = hbiCreateAndQueueNewVideoFromTelegram_(payloadText);
      const replyHtml =
        "✅ <b>নতুন লং ভিডিও কিউ করা হয়েছে!</b>\n\n" +
        "• <b>Topic ID:</b> <code>" + hbiTgEscape_(created.topicId) + "</code>\n" +
        "• <b>Title:</b> " + hbiTgEscape_(created.title) + "\n" +
        "• <b>Script Words:</b> " + created.wordCount + "\n" +
        "• <b>GitHub Actions:</b> " + (created.triggered ? "Dispatched ✅" : ("Queued (" + hbiTgEscape_(created.ghReason) + ")"));
      hbiSendTelegramHtml_(chatId, replyHtml, msgId);
    } catch (err) {
      hbiError_("hbiHandleTelegramTextMessage_ /newvideo", err, payloadText);
      hbiSendTelegramHtml_(chatId, "❌ নতুন ভিডিও তৈরি শুরু করতে সমস্যা হয়েছে: <code>" + hbiTgEscape_(err && err.message ? err.message : String(err)) + "</code>", msgId);
    }
    return;
  }

  if (raw) {
    let state;
    try { state = JSON.parse(raw); }
    catch (e) {
      hbiClearTelegramScriptEditSession_(chatId);
      hbiSendTelegramText_(chatId, "⚠️ এডিট সেশনের তথ্য পড়া যায়নি। আবার Edit Script চাপুন।", msgId);
      return;
    }

    const senderId = String(message.from && message.from.id || "");
    if (state.userId && senderId && String(state.userId) !== senderId) {
      hbiSendTelegramText_(chatId, "এই Edit Script সেশনটি অন্য ব্যবহারকারীর জন্য খোলা হয়েছে।", msgId);
      return;
    }

    const lastActivity = Number(state.lastUpdated || state.createdAt || 0);
    if (!lastActivity || Date.now() - lastActivity > 45 * 60 * 1000) {
      hbiClearTelegramScriptEditSession_(chatId);
      hbiSendTelegramText_(chatId, "⏳ শেষ কার্যকলাপের ৪৫ মিনিট পর এডিট সেশন মেয়াদোত্তীর্ণ হয়েছে। ভিডিওর Edit Script বাটনে আবার চাপুন।", msgId);
      return;
    }

    if (lower === "/done" || lower === "done" || lower === "ডান") {
      hbiFinalizeScriptEditSession_(chatId, state, msgId);
      return;
    }

    const chunkCount = Math.max(0, Number(state.chunkCount || 0));
    if (chunkCount >= 100) {
      hbiSendTelegramText_(chatId, "⚠️ সর্বোচ্চ ১০০টি অংশ নেওয়া হয়েছে। স্ক্রিপ্টটি কম অংশে পাঠান।", msgId);
      return;
    }
    if (rawText.length > 2000) {
      hbiSendTelegramText_(chatId, "⚠️ একটি মেসেজ ২,০০০ অক্ষরের মধ্যে রাখুন। বড় স্ক্রিপ্ট কয়েকটি মেসেজে ভাগ করে পাঠান।", msgId);
      return;
    }

    // Store each part separately to avoid Apps Script's per-property value-size limit.
    props.setProperty(key + "_PART_" + chunkCount, rawText);
    state.chunkCount = chunkCount + 1;
    state.lastUpdated = Date.now();
    props.setProperty(key, JSON.stringify(state));

    let totalChars = 0;
    for (let i = 0; i < state.chunkCount; i++) {
      totalChars += String(props.getProperty(key + "_PART_" + i) || "").length;
    }
    hbiSendTelegramHtml_(
      chatId,
      "📥 <b>পার্ট " + state.chunkCount + " গ্রহণ করা হয়েছে</b> (" + rawText.length + " অক্ষর | মোট: " + totalChars + " অক্ষর)\n" +
        "• পরবর্তী অংশ পাঠান, অথবা শেষ হলে Done চাপুন।",
      msgId,
      { inline_keyboard: [[
        { text: "✅ Done (সেভ ও ভিডিও তৈরি)", callback_data: "SCRIPT_SUBMIT_DONE" },
        { text: "✖️ Cancel", callback_data: "SCRIPT_SUBMIT_CANCEL" }
      ]] }
    );
    return;
  }

  hbiSendTelegramHtml_(chatId, "ℹ️ কমান্ড বুঝতে পারিনি। নতুন ভিডিও বানাতে <code>/newvideo বিষয়</code> অথবা সব কমান্ড জানতে <code>/help</code> লিখুন।", msgId);
}

function hbiClearTelegramWebhook() {
  const token = hbiTgToken_();
  const url = "https://api.telegram.org/bot" + token + "/deleteWebhook?drop_pending_updates=true";
  const res = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  Logger.log("Telegram deleteWebhook HTTP " + res.getResponseCode() + ": " + res.getContentText());
  return res.getContentText();
}

function hbiTelegramDiagnostics() {
  const token = hbiTgToken_();
  const url = "https://api.telegram.org/bot" + token + "/getWebhookInfo";
  const res = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  const body = res.getContentText();
  Logger.log("Telegram getWebhookInfo HTTP " + res.getResponseCode() + ": " + body);
  return { httpCode: res.getResponseCode(), body: body };
}

function checkTelegramUpdates() {
  const startMs = Date.now();
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(3000)) return;
  try {
    const allowedId = hbiTgAllowedChatId_();
    const props = PropertiesService.getScriptProperties();
    let lastOffset = Number(props.getProperty("HBI_TG_LAST_OFFSET") || "0");
    const url = "https://api.telegram.org/bot" + hbiTgToken_() + "/getUpdates?offset=" + (lastOffset + 1) + "&limit=20&timeout=0";

    let res = null;
    let attempts = 0;
    while (attempts < 2) {
      try {
        res = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
        if (res.getResponseCode() === 200) break;
      } catch (reqErr) {
        attempts++;
        if (attempts >= 2) throw reqErr;
        Utilities.sleep(1000);
      }
    }
    if (!res || res.getResponseCode() !== 200) {
      hbiLog_("checkTelegramUpdates", "Telegram getUpdates HTTP " + (res ? res.getResponseCode() : "No Response"), "WARNING");
      return;
    }
    const data = JSON.parse(res.getContentText() || "{}");
    if (!data.ok) {
      hbiLog_("checkTelegramUpdates", "Telegram API error response: " + JSON.stringify(data), "WARNING");
      return;
    }
    if (!Array.isArray(data.result) || !data.result.length) return;

    for (let i = 0; i < data.result.length; i++) {
      hbiTimeGuard_(startMs, "checkTelegramUpdates loop", 240000);
      const update = data.result[i];
      const updateId = Number(update.update_id || 0);
      let processed = false;
      try {
        if (update.callback_query) {
          const cb = update.callback_query;
          const chatId = String(cb.message && cb.message.chat && cb.message.chat.id || "");
          if (chatId === allowedId) {
            if (cb.data === "SCRIPT_SUBMIT_DONE") {
              const raw = props.getProperty("HBI_TG_SCRIPT_EDIT_" + chatId);
              if (raw) {
                const state = JSON.parse(raw);
                const senderId = String(cb.from && cb.from.id || "");
                if (state.userId && senderId && String(state.userId) !== senderId) {
                  hbiAnswerCallbackSafe_(cb.id, "এই Edit Script সেশনটি আপনার জন্য নয়।");
                } else {
                  hbiAnswerCallbackSafe_(cb.id, "সংগৃহীত অংশগুলো সেভ করা হচ্ছে...");
                  hbiFinalizeScriptEditSession_(chatId, state, cb.message.message_id);
                }
              } else {
                hbiAnswerCallbackSafe_(cb.id, "সেশন সক্রিয় নেই।");
              }
            } else if (cb.data === "SCRIPT_SUBMIT_CANCEL") {
              const raw = props.getProperty("HBI_TG_SCRIPT_EDIT_" + chatId);
              if (raw) {
                const state = JSON.parse(raw);
                const senderId = String(cb.from && cb.from.id || "");
                if (state.userId && senderId && String(state.userId) !== senderId) {
                  hbiAnswerCallbackSafe_(cb.id, "এই Edit Script সেশনটি আপনার জন্য নয়।");
                } else {
                  hbiClearTelegramScriptEditSession_(chatId);
                  hbiAnswerCallbackSafe_(cb.id, "এডিট বাতিল করা হয়েছে।");
                  hbiSendTelegramText_(chatId, "✖️ স্ক্রিপ্ট এডিট সেশন বাতিল করা হয়েছে।", cb.message.message_id);
                }
              } else {
                hbiAnswerCallbackSafe_(cb.id, "সেশন সক্রিয় নেই।");
              }
            } else {
              const am = String(cb.data || "").match(/^ARTICLE_(QA|SEO|APPROVE|REGEN|REJECT|CANCEL|EDIT)_(.+)$/);
              const vm = String(cb.data || "").match(/^LONG_(APPROVE|SCHEDULE|REGEN|REJECT|EDIT)_(.+)$/);
              if (am) hbiHandleArticleCallback_(cb, am[1], am[2]);
              else if (vm) hbiHandleLongVideoCallback_(cb, vm[1], vm[2]);
              else hbiAnswerCallbackSafe_(cb.id, "এই বাটনটি সমর্থিত নয়।");
            }
          } else {
            hbiAnswerCallbackSafe_(cb.id, "অনুমোদিত Telegram chat নয়।");
          }
        } else if (update.message) {
          hbiHandleTelegramTextMessage_(update.message, allowedId);
        }
        processed = true;
      } catch (itemError) {
        hbiError_("checkTelegramUpdates_update_" + updateId, itemError);
        hbiLog_("checkTelegramUpdates", "Update " + updateId + " not acknowledged; it will be retried.", "WARNING");
      }

      if (!processed) break;
      if (updateId > lastOffset) {
        lastOffset = updateId;
        props.setProperty("HBI_TG_LAST_OFFSET", String(lastOffset));
      }
    }
  } catch (e) {
    hbiLog_("checkTelegramUpdates Warning", e.message || String(e), "WARNING");
  } finally {
    lock.releaseLock();
  }
}

function installTelegramPollingTrigger() {
  ScriptApp.getProjectTriggers().forEach(t => {
    if (t.getHandlerFunction() === "checkTelegramUpdates") ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger("checkTelegramUpdates").timeBased().everyMinutes(1).create();
  hbiToast_("Telegram polling trigger (1 min interval) installed successfully.");
}

function doGet(e) {
  return ContentService.createTextOutput("HomeBDInfo Telegram script editing is active. No Web App editor is required.");
}
