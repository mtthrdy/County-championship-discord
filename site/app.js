const COMPETITIONS = {
  "county-championship": { name: "County Championship", short: "COUNTY CHAMPIONSHIP", root: season => `data/${season}`, awards: season => season === "2026" ? "data/awards.csv" : `data/${season}/awards.csv`, details: season => season === "2026" ? "data/gameweek-details.json" : `data/${season}/gameweek-details.json`, source: "Cricsheet County Championship ball-by-ball data" },
  "t20-blast": { name: "T20 Blast", short: "T20 BLAST", root: season => `data/t20-blast/${season}`, awards: season => season === "2026" ? "data/t20-blast/awards.csv" : `data/t20-blast/${season}/awards.csv`, details: season => season === "2026" ? "data/t20-blast/gameweek-details.json" : `data/t20-blast/${season}/gameweek-details.json`, source: "Cricsheet T20 Blast ball-by-ball data" },
  "one-day-cup": { name: "One Day Cup", short: "ONE DAY CUP", root: season => `data/one-day-cup/${season}`, awards: season => season === "2026" ? "data/one-day-cup/awards.csv" : `data/one-day-cup/${season}/awards.csv`, details: season => season === "2026" ? "data/one-day-cup/gameweek-details.json" : `data/one-day-cup/${season}/gameweek-details.json`, source: "Cricsheet One Day Cup ball-by-ball data" }
};
const pageParams = new URLSearchParams(window.location.search);
const requestedCompetition = pageParams.get("competition");
const requestedSeason = pageParams.get("season");
const VALID_SEASONS = new Set(["2025", "2026", "2027"]);
let competitionKey = COMPETITIONS[requestedCompetition] ? requestedCompetition : "county-championship";
let competition = COMPETITIONS[competitionKey];
let seasonData = null;
let playerIndex = [];
let awards = [];
let weeklyRatings = [];
let gameweekDetails = {};
let achievementIndex = new Map();
let showIneligible = false;
let leaderboardView = "overall";
let divisionFilter = "all";
let groundSummary = null;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

// Achievement marks are season- and competition-scoped, with counts supplied by the verified Cricsheet build.
function achievementIcon(type) {
  const circle = (n) => `<svg viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="14" r="11.5" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="14" y="18" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="${n === 200 ? 8 : 10}" font-weight="700" fill="currentColor">${n}</text></svg>`;
  const square = (n) => `<svg viewBox="0 0 28 28" aria-hidden="true"><rect x="3" y="3" width="22" height="22" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><text x="14" y="18" text-anchor="middle" font-family="IBM Plex Mono,monospace" font-size="10" font-weight="700" fill="currentColor">${n}</text></svg>`;
  const balls = (count) => `<svg viewBox="0 0 40 28" aria-hidden="true">${Array.from({length:count},(_,i)=>{const x=5+i*7.5;return `<circle cx="${x}" cy="14" r="3.2" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M${x-1.7} 11.4 Q${x+1.5} 14 ${x-1.7} 16.6" fill="none" stroke="var(--badge-seam,#a34a43)" stroke-width=".8"/>`;}).join("")}</svg>`;
  if (type === "potw") return `<svg viewBox="0 0 32 28" aria-hidden="true"><path d="M4 8l6 5 6-9 6 9 6-5-3 13H7L4 8z" fill="currentColor"/><path d="M7 23h18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="4" cy="7" r="2" fill="currentColor"/><circle cx="16" cy="3.5" r="2" fill="currentColor"/><circle cx="28" cy="7" r="2" fill="currentColor"/></svg>`;
  if (type === "fifties") return circle(50);
  if (type === "centuries") return circle(100);
  if (type === "double_centuries") return circle(200);
  if (type === "hat_tricks") return balls(3);
  if (type === "five_wicket_hauls") return square(5);
  if (type === "ten_wicket_hauls") return square(10);
  return "";
}
function achievementKey() {
  const rows = [
    [["potw", "POTW"], ["double_centuries", "200"], ["centuries", "100"], ["fifties", "50"]],
    [["hat_tricks", "Hat-trick"], ["five_wicket_hauls", "5-for"], ["ten_wicket_hauls", "10-for"]]
  ];
  const key = el("div", "achievement-key");
  key.append(el("p", "achievement-key-title", "Achievement key"));
  for (const definitions of rows) {
    const items = el("div", "achievement-key-items");
    for (const [type, label] of definitions) {
      const item = el("span", "achievement-key-item");
      item.innerHTML = achievementIcon(type) + "<span>" + label + "</span>";
      items.append(item);
    }
    key.append(items);
  }
  return key;
}
function achievementStrip(row) {
  const achievements = achievementIndex.get(`${row.player_id}|${row.team}`);
  if (!achievements) return null;
  const definitions = [
    ["potw", "Player of the Week"],
    ["double_centuries", "Double century"],
    ["centuries", "Century"],
    ["fifties", "Fifty"],
    ["hat_tricks", "Hat-trick"],
    ["five_wicket_hauls", "Five-wicket haul"],
    ["ten_wicket_hauls", "Ten-wicket match haul"]
  ];
  const earned = definitions.filter(([key]) => Number(achievements[key]) > 0);
  if (!earned.length) return null;
  const strip = el("div", "achievement-strip");
  strip.setAttribute("aria-label", "Player achievements");
  for (const [key, label] of earned) {
    const badge = el("span", "achievement-badge");
    badge.title = `${label} · ${achievements[key]}`;
    badge.setAttribute("aria-label", badge.title);
    badge.innerHTML = achievementIcon(key) + `<span>${achievements[key]}</span>`;
    strip.append(badge);
  }
  return strip;
}

function format(value, digits = 2) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : "—";
}
function parseCsv(source) {
  const lines = source.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = lines.shift().split(",");
  return lines.map(line => {
    const cells = line.match(/("(?:[^"]|"")*"|[^,]*)(,|$)/g) || [];
    const values = cells.map(cell => cell.replace(/,$/, "").replace(/^"|"$/g, "").replace(/""/g, '"'));
    return Object.fromEntries(headers.map((header, i) => [header, values[i] ?? ""]));
  });
}
async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Could not load ${path} (${response.status})`);
  return response.json();
}
async function getText(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Could not load ${path} (${response.status})`);
  return response.text();
}
function setStatus(message, warning = false) {
  const status = document.querySelector("#data-status");
  status.replaceChildren(el("span", warning ? "status-dot warning" : "status-dot"), el("span", "", message));
}
function awardJustification(award, role) {
  if (!award || !award.player || award.status !== "Awarded") return "";
  const surname = String(award.player).trim().split(/\s+/).pop();
  const season = String(award.season);
  const week = String(award.gameweek);
  const weekDetails = gameweekDetails?.[season]?.[week];
  const details = weekDetails?.players?.[`${role}|${award.player_id}|${award.team}`] || weekDetails?.[role];
  const innings = Array.isArray(details?.innings) ? details.innings : [];
  const score = Number(award.rating);
  const scoreText = Number.isFinite(score) ? score.toFixed(2) : null;
  const fmtStat = (value, digits = 1) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : null;

  if (role === "batter") {
    const runs = Number(award.runs);
    const best = innings.reduce((top, item) => {
      const value = Number(item?.batting?.runs);
      return Number.isFinite(value) && (!top || value > top.runs) ? { runs: value, balls: Number(item.batting.balls) } : top;
    }, null);
    const milestones = innings.map(item => Number(item?.batting?.runs)).filter(Number.isFinite);
    const hundred = milestones.some(value => value >= 100);
    const fifty = milestones.some(value => value >= 50);
    let first = Number.isFinite(runs) ? `${surname} scored ${runs} runs` : `${surname} produced the standout batting performance`;
    if (innings.length === 1 && best) {
      first += best.balls > 0 ? ` from ${best.balls} balls` : " in a single innings";
    } else if (best) {
      first += `, including ${best.runs} in an innings${best.balls > 0 ? ` from ${best.balls} balls` : ""}`;
    }
    first += ".";
    const rate = fmtStat(award.strike_rate, 1);
    const average = fmtStat(award.average, 1);
    const battingDrivers = [];
    if (hundred) battingDrivers.push("a century");
    else if (fifty) battingDrivers.push("an innings of 50 or more");
    if (rate) battingDrivers.push(`a strike rate of ${rate}`);
    else if (average) battingDrivers.push(`an average of ${average}`);
    let second = battingDrivers.length ? `The performance combined ${battingDrivers.join(" and ")}` : "The overall run-scoring return stood out";
    if (scoreText) second += `, earning the highest eligible batting rating of ${scoreText}/100 for the period.`;
    else second += " to secure the Batter of the Week award.";
    return first + " " + second;
  }

  const wickets = Number(award.wickets);
  const best = innings.reduce((top, item) => {
    const value = Number(item?.bowling?.wickets);
    return Number.isFinite(value) && (!top || value > top.wickets) ? { wickets: value, runs: Number(item.bowling.runs), overs: item.bowling.overs } : top;
  }, null);
  let first = Number.isFinite(wickets) ? `${surname} claimed ${wickets} wickets` : `${surname} produced the standout bowling performance`;
  if (best) first += `, including a spell of ${best.wickets} for ${Number.isFinite(best.runs) ? best.runs : "—"}${best.overs ? ` from ${best.overs} overs` : ""}`;
  first += ".";
  const average = fmtStat(award.average, 1);
  const economy = fmtStat(award.economy, 2);
  const bowlingDrivers = [];
  if (average) bowlingDrivers.push(`a bowling average of ${average}`);
  if (economy) bowlingDrivers.push(`an economy rate of ${economy}`);
  let second = bowlingDrivers.length ? `${bowlingDrivers.join(" and ")} underlined the quality of the wicket-taking return` : "The wicket-taking return stood out";
  if (scoreText) second += `, earning the highest eligible bowling rating of ${scoreText}/100 for the period.`;
  else second += " to secure the Bowler of the Week award.";
  return first + " " + second;
}

function showAward(targetId, award, role, interactive = true) {
  const card = document.getElementById(targetId);
  const name = card.querySelector(".award-player h3");
  const county = card.querySelector(".award-player p");
  const score = card.querySelector(".award-score strong");
  const stats = card.querySelector(".award-stats");
  card.querySelector(".award-justification")?.remove();
  if (!award || !award.player) {
    name.textContent = "No qualifying performance";
    county.textContent = "—";
    score.textContent = "—";
    stats.textContent = "No award recorded for this gameweek.";
    makeAwardCardInteractive(card, null, role);
    return;
  }
  name.textContent = award.player;
  county.textContent = award.team || "County not recorded";
  score.textContent = format(award.rating);
  stats.textContent = role === "batter"
    ? `${award.runs || 0} runs · Average ${format(award.average)} · SR ${format(award.strike_rate)}`
    : `${award.wickets || 0} wickets · Average ${format(award.average)} · Economy ${format(award.economy)}`;
  const justification = awardJustification(award, role);
  if (justification) card.append(el("p", "award-justification", justification));
  makeAwardCardInteractive(card, interactive ? award : null, role);
}
function weeklyDivisionAward(gameweek, role, division) {
  const season = Number(document.querySelector("#season-select").value);
  const candidates = weeklyRatings.filter(row => Number(row.season) === season
    && Number(row.gameweek) === Number(gameweek)
    && row.role === role
    && row.division === division
    && (role === "batter" ? Number(row.runs) >= 50 : Number(row.wickets) >= 3));
  candidates.sort((a, b) => {
    const rating = Number(b.rating) - Number(a.rating);
    if (rating) return rating;
    if (role === "batter") return Number(b.runs) - Number(a.runs)
      || Number(b.average || -1) - Number(a.average || -1)
      || Number(b.strike_rate || -1) - Number(a.strike_rate || -1);
    return Number(b.wickets) - Number(a.wickets)
      || Number(a.average || Infinity) - Number(b.average || Infinity)
      || Number(a.economy || Infinity) - Number(b.economy || Infinity);
  });
  const winner = candidates[0];
  return winner ? {...winner, season, gameweek, status: "Awarded"} : null;
}
function renderAwards(rows) {
  const season = Number(document.querySelector("#season-select").value);
  const seasonRows = rows.filter(row => Number(row.season) === season);
  const completed = seasonRows.filter(row => row.status === "Awarded");
  const isCounty = competitionKey === "county-championship";
  const showDivisionAwards = isCounty && weeklyRatings.length > 0;
  document.querySelector(".award-grid").classList.toggle("award-grid--standard", !showDivisionAwards);
  document.getElementById("overall-award").hidden = !showDivisionAwards;
  document.getElementById("div2-batter-award").hidden = !showDivisionAwards;
  document.getElementById("div2-bowler-award").hidden = !showDivisionAwards;
  document.querySelector("#batter-award .award-label").textContent = showDivisionAwards ? "DIVISION 1 BATTER OF THE WEEK" : "BATTER OF THE WEEK";
  document.querySelector("#bowler-award .award-label").textContent = showDivisionAwards ? "DIVISION 1 BOWLER OF THE WEEK" : "BOWLER OF THE WEEK";

  if (!completed.length) {
    document.querySelector("#gameweek-label").textContent = "No awards published yet";
    if (showDivisionAwards) showAward("overall-award", null, "batter");
    showAward("batter-award", null, "batter");
    showAward("bowler-award", null, "bowler");
    if (showDivisionAwards) {
      showAward("div2-batter-award", null, "batter", false);
      showAward("div2-bowler-award", null, "bowler", false);
    }
  } else {
    const latestWeek = Math.max(...completed.map(row => Number(row.gameweek)));
    const weekRows = seasonRows.filter(row => Number(row.gameweek) === latestWeek);
    document.querySelector("#gameweek-label").textContent = weekRows.find(row => row.stage_label)?.stage_label || (isCounty ? "Gameweek " + latestWeek : "Match period " + latestWeek);
    const batter = weekRows.find(row => row.award === "Batter of the Week");
    const bowler = weekRows.find(row => row.award === "Bowler of the Week");
    if (showDivisionAwards) {
      const overall = [batter, bowler].filter(row => row && row.player)
        .sort((a, b) => Number(b.rating) - Number(a.rating))[0] || null;
      const overallRole = overall?.award === "Bowler of the Week" ? "bowler" : "batter";
      showAward("overall-award", overall, overallRole);
      showAward("batter-award", weeklyDivisionAward(latestWeek, "batter", "Division One"), "batter");
      showAward("bowler-award", weeklyDivisionAward(latestWeek, "bowler", "Division One"), "bowler");
      showAward("div2-batter-award", weeklyDivisionAward(latestWeek, "batter", "Division Two"), "batter");
      showAward("div2-bowler-award", weeklyDivisionAward(latestWeek, "bowler", "Division Two"), "bowler");
    } else {
      showAward("batter-award", batter, "batter");
      showAward("bowler-award", bowler, "bowler");
    }
  }
  renderAwardHistory(seasonRows);
}

function makeAwardCardInteractive(card, award, role) {
  if (!award || !award.player || award.status !== "Awarded") {
    card.classList.remove("is-clickable");
    card.removeAttribute("role");
    card.removeAttribute("tabindex");
    card.removeAttribute("aria-label");
    card.querySelector(".award-card-action")?.remove();
    card.onclick = null;
    card.onkeydown = null;
    return;
  }
  card.classList.add("is-clickable");
  card.setAttribute("role", "button");
  card.setAttribute("tabindex", "0");
  card.setAttribute("aria-label", "View " + award.player + "'s " + role + " scorecard for " + (award.stage_label || (competitionKey === "county-championship" ? "gameweek " : "match period ") + award.gameweek));
  if (!card.querySelector(".award-card-action")) card.append(el("span", "award-card-action", "VIEW SCORECARD ↗"));
  card.onclick = () => openAwardDetails(award, role);
  card.onkeydown = event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openAwardDetails(award, role);
    }
  };
}
function scorecardMetric(label, value) {
  const item = el("div", "scorecard-metric");
  item.append(el("span", "scorecard-metric-label", label), el("strong", "", value));
  return item;
}
function openAwardDetails(award, role, titleContext = null) {
  const dialog = document.querySelector("#scorecard-dialog");
  const title = document.querySelector("#scorecard-title");
  const subtitle = document.querySelector("#scorecard-subtitle");
  const content = document.querySelector("#scorecard-content");
  const season = String(award.season);
  const week = String(award.gameweek);
  const stageLabel = award.stage_label || (competitionKey === "county-championship" ? "Gameweek " + week : "Match period " + week);
  const detailRecord = gameweekDetails && gameweekDetails[season] && gameweekDetails[season][week]
    ? gameweekDetails[season][week] : null;
  const details = detailRecord
    ? (detailRecord.players?.[`${role}|${award.player_id}|${award.team}`] || detailRecord[role] || null)
    : null;
  title.textContent = award.player + " · " + (titleContext || ((role === "batter" ? "Batter" : "Bowler") + " of the Week"));
  subtitle.textContent = (award.team || "County not recorded") + " · " + stageLabel + " · " + (award.data_status || "Data status unavailable");
  content.replaceChildren();

  const justification = awardJustification(award, role);
  if (justification) content.append(el("p", "award-justification scorecard-justification", justification));

  if (award.data_status === "Provisional") {
    content.append(el("p", "scorecard-notice", "Provisional gameweek: these figures cover the complete match data available and may not include every scheduled fixture."));
  }
  if (!details || details.player !== award.player || details.team !== award.team || !details.innings || !details.innings.length) {
    content.append(el("p", "empty-cell", "The innings-by-innings scorecard is not available for this award yet. The award summary remains available above."));
  } else {
    for (const innings of details.innings) {
      const card = el("section", "scorecard-innings");
      const dateLabel = innings.date
        ? new Date(innings.date + "T00:00:00Z").toLocaleDateString("en-GB", {day:"numeric",month:"short",year:"numeric",timeZone:"UTC"})
        : "Date unavailable";
      const heading = el("div", "scorecard-innings-heading");
      heading.append(el("div", "", innings.team + " v " + innings.opposition));
      heading.append(el("span", "", dateLabel + " · " + (innings.stage_label || innings.division || competition.name) + " · Innings " + innings.innings));
      card.append(heading);
      const grid = el("div", "scorecard-metrics");
      if (role === "batter" && innings.batting) {
        const stats = innings.batting;
        grid.append(
          scorecardMetric("Runs", String(stats.runs)),
          scorecardMetric("Balls", String(stats.balls)),
          scorecardMetric("Fours", String(stats.fours)),
          scorecardMetric("Sixes", String(stats.sixes))
        );
        card.append(grid, el("p", "scorecard-dismissal", "Dismissal: " + (stats.dismissal || "Not recorded")));
      } else if (role === "bowler" && innings.bowling) {
        const stats = innings.bowling;
        grid.append(
          scorecardMetric("Wickets", String(stats.wickets)),
          scorecardMetric("Runs", String(stats.runs)),
          scorecardMetric("Overs", stats.overs),
          scorecardMetric("Economy", format(stats.economy)),
          scorecardMetric("Maidens", String(stats.maidens)),
          scorecardMetric("Wides / no-balls", stats.wides + " / " + stats.no_balls)
        );
        card.append(grid);
      }
      content.append(card);
    }
  }
  content.append(el("p", "scorecard-source", "Source: " + competition.source + " · ODC-BY 1.0."));
  if (typeof dialog.showModal === "function") dialog.showModal();
}

function renderAwardHistory(rows) {
  const container = document.querySelector("#award-history-list");
  const note = document.querySelector("#award-history-note");
  if (!container) return;
  container.replaceChildren();
  const weeks = [...new Set(rows.map(row => Number(row.gameweek)))].sort((a, b) => b - a);
  if (!weeks.length) {
    container.append(el("p", "empty-cell", "Award history will appear here when data is available."));
    note.textContent = competitionKey === "county-championship" ? "Award history will appear here once gameweeks have been processed." : "Award history will appear here as group-stage periods and knockout rounds are processed.";
    return;
  }
  const hasDivisionAwards = competitionKey === "county-championship" && weeklyRatings.length > 0;
  note.textContent = `${weeks.length} ${competitionKey === "county-championship" ? "gameweeks" : "match periods and knockout stages"} in the archive. Select a winner to view the awards and scorecards. Provisional data is clearly marked.`;
  const dialog = document.querySelector("#history-dialog");
  const dialogTitle = document.querySelector("#history-dialog-title");
  const dialogSubtitle = document.querySelector("#history-dialog-subtitle");
  const dialogContent = document.querySelector("#history-dialog-content");
  const closeButton = document.querySelector("#history-dialog-close");
  if (closeButton) closeButton.onclick = () => dialog.close();
  if (dialog) dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
  for (const week of weeks) {
    const weekRows = rows.filter(row => Number(row.gameweek) === week);
    const batter = weekRows.find(row => row.award === "Batter of the Week");
    const bowler = weekRows.find(row => row.award === "Bowler of the Week");
    const overall = [batter, bowler].filter(row => row && row.status === "Awarded" && row.player)
      .sort((a, b) => Number(b.rating) - Number(a.rating))[0] || null;
    const provisional = weekRows.some(row => row.data_status === "Provisional");
    const stageLabel = weekRows.find(row => row.stage_label)?.stage_label || (competitionKey === "county-championship" ? "Gameweek " + week : "Match period " + week);
    const tile = el("button", "history-week-tile");
    tile.type = "button";
    tile.setAttribute("aria-label", overall
      ? `View ${overall.player}, ${overall.team}, Player of the Week score ${format(overall.rating)}`
      : "View awards for " + stageLabel);
    tile.append(el("span", "history-week-reference", stageLabel));
    const summary = el("span", "history-week-summary");
    summary.append(el("strong", "history-week-player", overall?.player || "No overall award recorded"));
    summary.append(el("span", "history-week-county", overall?.team || "—"));
    const score = el("span", "history-week-score");
    score.append(el("strong", "", overall ? format(overall.rating) : "—"), el("span", "", "/ 100"));
    tile.append(summary, score);
    if (provisional) tile.append(el("span", "history-status provisional", "PROVISIONAL"));
    tile.append(el("span", "history-week-open", "VIEW AWARDS  ↗"));
    tile.onclick = () => {
      dialogTitle.textContent = stageLabel + " · Players of the Week";
      dialogSubtitle.textContent = provisional ? "Provisional data · figures may not include every scheduled fixture" : "Award winners and performance summaries";
      dialogContent.replaceChildren();
      const cards = el("div", "history-award-grid");
      if (hasDivisionAwards) {
        cards.append(
          historyAwardCard(weeklyDivisionAward(week, "batter", "Division One"), "batter", "DIVISION 1 BATTER OF THE WEEK"),
          historyAwardCard(weeklyDivisionAward(week, "bowler", "Division One"), "bowler", "DIVISION 1 BOWLER OF THE WEEK"),
          historyAwardCard(weeklyDivisionAward(week, "batter", "Division Two"), "batter", "DIVISION 2 BATTER OF THE WEEK"),
          historyAwardCard(weeklyDivisionAward(week, "bowler", "Division Two"), "bowler", "DIVISION 2 BOWLER OF THE WEEK")
        );
      } else {
        cards.append(historyAwardCard(batter, "batter"), historyAwardCard(bowler, "bowler"));
      }
      dialogContent.append(cards);
      if (typeof dialog.showModal === "function") dialog.showModal();
    };
    container.append(tile);
  }
}

function historyAwardCard(award, role, label) {
  const awarded = award && award.status === "Awarded" && award.player;
  const card = el("article", "award-card history-award-card");
  const top = el("div", "award-top");
  top.append(el("span", "award-label", label || (role === "batter" ? "BATTER OF THE WEEK" : "BOWLER OF THE WEEK")));
  top.append(el("span", role === "batter" ? "award-symbol bat-icon" : "award-symbol ball-icon"));
  const player = el("div", "award-player");
  player.append(el("h3", "", awarded ? award.player : "No qualifying performance"));
  player.append(el("p", "", awarded ? (award.team || "County not recorded") : "—"));
  const score = el("div", "award-score");
  score.append(el("strong", "", awarded ? format(award.rating) : "—"));
  score.append(el("span", "", "/ 100"));
  const stats = role === "batter"
    ? (awarded ? `${award.runs || 0} runs · Average ${format(award.average)} · SR ${format(award.strike_rate)}` : "No award recorded for this gameweek.")
    : (awarded ? `${award.wickets || 0} wickets · Average ${format(award.average)} · Economy ${format(award.economy)}` : "No award recorded for this gameweek.");
  card.append(top, player, score, el("p", "award-stats", stats));
  const justification = awarded ? awardJustification(award, role) : "";
  if (justification) card.append(el("p", "award-justification", justification));
  if (awarded) makeAwardCardInteractive(card, award, role);
  return card;
}
function playerTypeIcon(type) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 28 28");
  svg.setAttribute("class", "role-icon");
  svg.setAttribute("aria-hidden", "true");
  const add = (tag, attrs) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
    svg.append(node);
  };
  if (type === "batter" || type === "all-rounder") {
    add("path", {d:"M7 21.8 5.9 20.7 17.1 5.3 19.7 3.8 22.1 6.2 20.6 8.8 5.2 20Z",fill:"#dcebd5",stroke:"#b7d7a5","stroke-width":".8"});
    add("path", {d:"m18.2 4.2 2.5 2.5",stroke:"#78966f","stroke-width":"2.1","stroke-linecap":"round"});
  }
  if (type === "bowler" || type === "all-rounder") {
    add("circle", {cx:"17.8",cy:"18.1",r:"6.1",fill:"#b7d7a5",stroke:"#e4eee1","stroke-width":".7"});
    add("path", {d:"M14.1 13.4c2.8 2.2 4.7 4.2 7.3 9",fill:"none",stroke:"#6c8b66","stroke-width":"1.1"});
  }
  return svg;
}
function movementCell(row) {
  const movement = row.movement || "new";
  if (movement === "up") {
    const amount = row.previous_rank ? row.previous_rank - row.rank : "";
    return el("td", "movement movement-up", amount ? `↑ ${amount}` : "↑");
  }
  if (movement === "down") {
    const amount = row.previous_rank ? row.rank - row.previous_rank : "";
    return el("td", "movement movement-down", amount ? `↓ ${amount}` : "↓");
  }
  if (movement === "unchanged") return el("td", "movement movement-same", "—");
  return el("td", "movement movement-new", "NEW");
}
function playerNameCell(row) {
  const cell = el("td", "player-name");
  const button = el("button", "player-name-button");
  button.type = "button";
  button.append(playerTypeIcon(row.player_type), document.createTextNode(row.player));
  button.setAttribute("aria-label", "View " + row.player + "'s season statistics");
  button.addEventListener("click", () => openPlayerDetails(row));
  cell.append(button);
  return cell;
}
function seasonFigures(row) {
  const bat = row.batting;
  const bowl = row.bowling;
  const parts = [];
  if (row.player_type === "batter" && bat) parts.push(`${bat.runs ?? "—"} runs · Avg ${format(bat.average)} · SR ${format(bat.strike_rate)}`);
  else if (row.player_type === "bowler" && bowl) parts.push(`${bowl.wickets ?? "—"} wkts · Avg ${format(bowl.average)} · Econ ${format(bowl.economy)}`);
  else if (row.player_type === "all-rounder") {
    if (bat) parts.push(`${bat.runs ?? "—"} runs`);
    if (bowl) parts.push(`${bowl.wickets ?? "—"} wkts`);
  }
  return parts.join(" · ") || "—";
}
function playerFormCell(row) {
  const scoresByWeek = new Map();
  for (const rating of weeklyRatings) {
    if (rating.player_id !== row.player_id || rating.team !== row.team) continue;
    const week = Number(rating.gameweek);
    const score = Number(rating.rating);
    if (!Number.isFinite(week) || !Number.isFinite(score)) continue;
    const previous = scoresByWeek.get(week);
    if (!previous || score > Number(previous.rating)) scoresByWeek.set(week, rating);
  }
  const scores = [...scoresByWeek.entries()].sort((a, b) => a[0] - b[0]).slice(-5);
  const cell = el("td", "form-cell");
  if (!scores.length) { cell.append(el("span", "form-empty", "—")); return cell; }
  const strip = el("div", "form-strip" + (scores.length < 5 ? " form-strip--short" : ""));
  strip.setAttribute("aria-label", "Last five weekly player ratings, oldest to newest. Select a score to view the match scorecard.");
  for (const [week, rating] of scores) {
    const score = Number(rating.rating);
    const marker = el("button", "form-score", format(score));
    marker.type = "button";
    const intensity = Math.max(0, Math.min(100, score)) / 100;
    const lightness = 95 - intensity * 57;
    const palette = competitionKey === "t20-blast"
      ? { hue: 342, saturation: 78, text: "#ffffff" }
      : competitionKey === "one-day-cup"
        ? { hue: 210, saturation: 70, text: "#ffffff" }
        : { hue: 112, saturation: 27, text: "#243a2b" };
    marker.style.backgroundColor = "hsl(" + palette.hue + " " + palette.saturation + "% " + lightness + "%)";
    marker.style.color = intensity >= 0.58 && competitionKey !== "county-championship" ? "#ffffff"
      : competitionKey === "county-championship" && intensity >= 0.58 ? "#ffffff" : palette.text;
    const stageLabel = rating.stage_label || (competitionKey === "county-championship" ? "Gameweek " + week : "Match period " + week);
    marker.title = "View " + row.player + "'s " + stageLabel + " scorecard · " + format(score);
    marker.setAttribute("aria-label", marker.title);
    marker.addEventListener("click", () => {
      const award = {
        ...rating,
        season: Number(rating.season),
        gameweek: week,
        status: "Awarded",
        stage_label: stageLabel
      };
      openAwardDetails(award, rating.role);
    });
    strip.append(marker);
  }
  cell.append(strip);
  return cell;
}
function renderLeaderboard(data) {
  const body = document.querySelector("#leaderboard-body");
  body.replaceChildren();
  const sourceRows = showIneligible ? (data?.overall_all || data?.overall || []) : (data?.overall || []);
  const disciplineKey = leaderboardView === "batters" ? "batting" : leaderboardView === "bowlers" ? "bowling" : null;
  let rows = sourceRows;
  if (disciplineKey) {
    const wantedType = leaderboardView === "batters" ? "batter" : "bowler";
    rows = sourceRows
      .filter(row => (row.player_type === wantedType || row.player_type === "all-rounder")
        && row[disciplineKey]
        && (showIneligible || row[disciplineKey].eligible !== false))
      .sort((a, b) => (Number(b[disciplineKey].rating) || 0) - (Number(a[disciplineKey].rating) || 0) || a.player.localeCompare(b.player));
  }
  if (divisionFilter !== "all") rows = rows.filter(row => row.division === divisionFilter);
  if (!rows.length) {
    const tr = el("tr"), td = el("td", "empty-cell", "No qualifying players are available in this view.");
    td.colSpan = 8; tr.append(td); body.append(tr);
    const count = document.querySelector("#leaderboard-count");
    if (count) count.textContent = "No players match the selected view and eligibility settings.";
    return;
  }
  const count = document.querySelector("#leaderboard-count");
  if (count) {
    const wantedType = leaderboardView === "batters" ? "batter" : "bowler";
    const divisionSource = divisionFilter === "all" ? sourceRows : sourceRows.filter(row => row.division === divisionFilter);
    const eligibleCount = disciplineKey
      ? divisionSource.filter(row => (row.player_type === wantedType || row.player_type === "all-rounder")
        && row[disciplineKey] && row[disciplineKey].eligible !== false).length
      : (divisionFilter === "all" ? (data?.overall || []).length : divisionSource.filter(row => row.eligible !== false).length);
    count.textContent = showIneligible
      ? `Showing ${rows.length} players, including ${Math.max(0, rows.length - eligibleCount)} below the 75% threshold.`
      : `Showing all ${rows.length} qualifying ${disciplineKey === "batting" ? "batters" : disciplineKey === "bowling" ? "bowlers" : "players"}.`;
  }
  for (const [index, row] of rows.entries()) {
    const discipline = disciplineKey ? row[disciplineKey] : null;
    const eligible = disciplineKey ? discipline.eligible !== false : row.eligible !== false;
    const figures = disciplineKey === "batting"
      ? `${discipline.runs ?? "—"} runs · Avg ${format(discipline.average)} · SR ${format(discipline.strike_rate)}`
      : disciplineKey === "bowling"
        ? `${discipline.wickets ?? "—"} wkts · Avg ${format(discipline.average)} · Econ ${format(discipline.economy)}`
        : seasonFigures(row);
    const tr = document.createElement("tr");
    if (!eligible) tr.classList.add("ineligible-row");
    const cells = [
       el("td", "position", String(disciplineKey || divisionFilter !== "all" ? index + 1 : row.rank ?? "—")),
      disciplineKey || divisionFilter !== "all" ? el("td", "movement movement-same", "—") : movementCell(row),
      playerNameCell(row),
      el("td", "county", row.team),
      el("td", "type", !eligible ? `${row.player_type} · Below 75%` : row.player_type),
      el("td", "figures", figures),
      el("td", "rating numeric", format(disciplineKey ? discipline.rating : row.rating)),
      playerFormCell(row)
    ];
    cells.forEach(tr.appendChild.bind(tr));
    body.append(tr);
  }
}
function metricLine(label, value) {
  return el("p", "", `${label}: ${value}`);
}
function disciplinePanel(label, data, type) {
  const panel = el("div", "discipline");
  panel.append(el("strong", "", label));
  if (!data) {
    panel.append(metricLine("Ranking", "No recorded figures"));
    return panel;
  }
  const rank = data.rank ? `#${data.rank}` : "Not ranked";
  panel.append(metricLine(type === "batting" ? "Overall batting rank" : "Overall bowling rank", rank));
  panel.append(metricLine("Rating", `${format(data.rating)} / 100`));
  if (type === "batting") {
    panel.append(metricLine("Runs", data.runs ?? "—"));
    panel.append(metricLine("Average", format(data.average)));
    panel.append(metricLine("Strike rate", format(data.strike_rate)));
    panel.append(metricLine("Team runs share", data.team_run_share == null ? "—" : `${format(data.team_run_share * 100, 1)}%`));
  } else {
    panel.append(metricLine("Wickets", data.wickets ?? "—"));
    panel.append(metricLine("Average", format(data.average)));
    panel.append(metricLine("Economy", format(data.economy)));
    panel.append(metricLine("Team wickets share", data.team_wicket_share == null ? "—" : `${format(data.team_wicket_share * 100, 1)}%`));
  }
  return panel;
}
function openPlayerDetails(row) {
  const dialog = document.querySelector("#player-dialog");
  const title = document.querySelector("#player-title");
  const subtitle = document.querySelector("#player-subtitle");
  const content = document.querySelector("#player-content");
  title.textContent = row.player + " · Season statistics";
  subtitle.textContent = row.team + " · " + (row.player_type || "Player").replace("-", " ");
  content.replaceChildren();
  const achievements = achievementStrip(row);
  if (achievements) content.append(achievements);

  // The leaderboard summary contains overall ratings, while the player dataset
  // carries the separately calculated discipline ranks.
  const detailed = playerIndex.find(player =>
    player.player_id === row.player_id && player.team === row.team
  ) || {};
  const batting = row.batting ? {
    ...row.batting,
    rank: detailed.batting?.rank ?? null,
    eligible: detailed.batting?.eligible ?? row.batting.eligible,
    county_completed_matches: detailed.batting?.county_completed_matches ?? row.batting.county_completed_matches ?? null,
    appearance_threshold: detailed.batting?.appearance_threshold ?? row.batting.appearance_threshold ?? null
  } : null;
  const bowling = row.bowling ? {
    ...row.bowling,
    rank: detailed.bowling?.rank ?? null,
    eligible: detailed.bowling?.eligible ?? row.bowling.eligible,
    county_completed_matches: detailed.bowling?.county_completed_matches ?? row.bowling.county_completed_matches ?? null,
    appearance_threshold: detailed.bowling?.appearance_threshold ?? row.bowling.appearance_threshold ?? null
  } : null;

  const overview = el("div", "player-season-overview");
  overview.append(
    scorecardMetric("Season rating", format(row.rating) + " / 100"),
    scorecardMetric("Player of the Season rank", row.rank ? "#" + row.rank : "Not ranked")
  );
  content.append(overview);

  const disciplines = el("div", "player-season-disciplines");
  const bowlerFirst = (row.player_type || "").toLowerCase().includes("bowler") && !(row.player_type || "").toLowerCase().includes("all-rounder");
  if (bowlerFirst) {
    if (bowling) disciplines.append(disciplinePanel("BOWLING", bowling, "bowling"));
    if (batting) disciplines.append(disciplinePanel("BATTING", batting, "batting"));
  } else {
    if (batting) disciplines.append(disciplinePanel("BATTING", batting, "batting"));
    if (bowling) disciplines.append(disciplinePanel("BOWLING", bowling, "bowling"));
  }
  content.append(disciplines);

  const appearanceSources = [batting, bowling].filter(Boolean);
  const appearances = Math.max(0, ...appearanceSources.map(item => Number(item.appearances) || 0));
  const completedValues = appearanceSources.map(item => item.county_completed_matches).filter(value => value !== null && value !== undefined && value !== "");
  const thresholdValues = appearanceSources.map(item => item.appearance_threshold).filter(value => value !== null && value !== undefined && value !== "");
  const completed = completedValues.length ? Math.max(...completedValues.map(Number)) : null;
  const threshold = thresholdValues.length ? Math.max(...thresholdValues.map(Number)) : null;
  const eligibility = el("p", "player-eligibility");
  eligibility.textContent = `Eligibility: ${row.eligible === false ? "Below the 75% threshold" : "Meets the 75% threshold"} · ${appearances} appearances from ${completed ?? "—"} completed county matches (minimum ${threshold ?? "—"})`;
  content.append(eligibility);
  content.append(el("p", "scorecard-source", "Season figures from the published County Championship player ratings dataset."));
  content.append(achievementKey());
  if (typeof dialog.showModal === "function") dialog.showModal();
}

function renderSearch(query) {
  const container = document.querySelector("#search-results");
  container.replaceChildren();
  const term = query.trim().toLocaleLowerCase();
  if (!term) {
    container.append(el("p", "muted", "Search the season's player records."));
    return;
  }
  // Scorecard feeds sometimes provide initials rather than a player's
  // commonly used name. Keep the source name/ID intact, but make key aliases
  // searchable and use the familiar name in the search result.
  const playerAliases = { "HC Brook": "Harry Brook" };
  const matches = playerIndex.filter(row =>
    (row.player || "").toLocaleLowerCase().includes(term) ||
    (playerAliases[row.player] || "").toLocaleLowerCase().includes(term) ||
    (row.team || "").toLocaleLowerCase().includes(term)
  ).slice(0, 20);
  if (!matches.length) {
    container.append(el("p", "muted", "No players found. Check the spelling or try a county name."));
    return;
  }
  for (const row of matches) {
    const card = el("article", "player-result");
    const heading = el("h3", "search-player-heading");
    heading.append(playerTypeIcon(row.player_type || (row.batting && row.bowling ? "all-rounder" : row.batting ? "batter" : "bowler")), document.createTextNode(playerAliases[row.player] || row.player));
    card.append(heading);
    card.append(el("p", "subline", `${row.team}`));
    const achievements = achievementStrip(row);
    if (achievements) card.append(achievements);
    const grid = el("div", "result-disciplines");
    const bowlerFirst = (row.player_type || "").toLowerCase().includes("bowler") && !(row.player_type || "").toLowerCase().includes("all-rounder");
    if (bowlerFirst) {
      if (row.bowling) grid.append(disciplinePanel("BOWLING", row.bowling, "bowling"));
      if (row.batting) grid.append(disciplinePanel("BATTING", row.batting, "batting"));
    } else {
      if (row.batting) grid.append(disciplinePanel("BATTING", row.batting, "batting"));
      if (row.bowling) grid.append(disciplinePanel("BOWLING", row.bowling, "bowling"));
    }
    card.append(grid);
    card.append(achievementKey());
    container.append(card);
  }
  if (matches.length === 20) container.append(el("p", "muted", "Showing the first 20 matches. Refine your search to narrow the results."));
}

const GROUND_HOME_COUNTIES = {
  "College Ground, Cheltenham": "Gloucestershire",
  "County Ground, Bristol": "Gloucestershire",
  "County Ground, Northampton": "Northamptonshire",
  "Edgbaston": "Warwickshire",
  "Grace Road, Leicester": "Leicestershire",
  "Headingley": "Yorkshire",
  "Lord's": "Middlesex",
  "Merchant Taylors' School Ground, Northwood": "Middlesex",
  "New Road, Worcester": "Worcestershire",
  "North Marine Road Ground, Scarborough": "Yorkshire",
  "Old Trafford": "Lancashire",
  "Queen's Park, Chesterfield": "Derbyshire",
  "Riverside Ground, Chester-le-Street": "Durham",
  "Sophia Gardens, Cardiff": "Glamorgan",
  "St Lawrence Ground, Canterbury": "Kent",
  "Stanley Park, Blackpool": "Lancashire",
  "The County Ground, Beckenham": "Kent",
  "The County Ground, Chelmsford": "Essex",
  "The County Ground, Derby": "Derbyshire",
  "The County Ground, Hove": "Sussex",
  "The County Ground, Taunton": "Somerset",
  "The Oval": "Surrey",
  "The Rose Bowl, Southampton": "Hampshire",
  "Trafalgar Road Ground, Southport": "Lancashire",
  "Trent Bridge": "Nottinghamshire",
  "York Cricket Club": "Yorkshire"
};
function renderDeckCheck(data, season) {
  const section = document.querySelector("#deck-check");
  const grid = document.querySelector("#deck-check-grid");
  const meta = document.querySelector("#deck-check-meta");
  if (!section || !grid) return;
  const enabled = competitionKey === "county-championship";
  section.hidden = !enabled;
  if (!enabled) return;
  grid.replaceChildren();
  if (!data || !Array.isArray(data.grounds) || !data.grounds.length) {
    meta.textContent = season + " · data unavailable";
    grid.append(el("p", "muted", "Ground analysis is not available for this season yet."));
    return;
  }
  meta.textContent = season + " · " + data.grounds.length + " grounds";
  const grounds = [...data.grounds].sort((a, b) => a.venue.localeCompare(b.venue));
  for (const ground of grounds) {
    const card = el("article", "deck-card");
    const header = el("div", "deck-card-header");
    const identity = el("div", "deck-card-identity");
    identity.append(el("h3", "", ground.venue), el("p", "deck-county", GROUND_HOME_COUNTIES[ground.venue] || "County not confirmed"));
    header.append(identity, el("span", "deck-sample", `${ground.matches} ${ground.matches === 1 ? "match" : "matches"} · ${ground.innings} innings`));
    card.append(header);
    const metrics = el("div", "deck-metrics");
    const values = [
      ["AVG. INNINGS", format(ground.average_innings_score, 1)],
      ["RUN RATE", format(ground.average_run_rate, 2)],
      ["WICKETS / INN.", format(ground.average_wickets_per_innings, 1)]
    ];
    for (const [label, value] of values) {
      const metric = el("div", "deck-metric");
      metric.append(el("span", "", label), el("strong", "", value));
      metrics.append(metric);
    }
    card.append(metrics);
    if (Number(ground.matches) < 5) card.append(el("p", "deck-small-sample", "Smaller sample · interpret with care"));
    grid.append(card);
  }
}


const FIXTURE_RATING_SOURCES = {
  "county-championship": ["data/2027/weekly-ratings.csv", "data/weekly-ratings.csv"],
  "t20-blast": ["data/t20-blast/2027/ratings.csv", "data/t20-blast/2026/ratings.csv"],
  "one-day-cup": ["data/one-day-cup/2027/ratings.csv", "data/one-day-cup/2026/ratings.csv"]
};
let fixtureRows = [];
let fixtureRatingsByCompetition = {};
const fixtureScorecardDetailsCache = new Map();

function fixtureTeamKey(value) {
  const raw = String(value || "").toLowerCase().trim();
  const aliases = {
    "bristol lions":"gloucestershire",
    "derbyshire falcons":"derbyshire",
    "durham":"durham",
    "essex":"essex",
    "glamorgan":"glamorgan",
    "hampshire hawks":"hampshire",
    "kent spitfires":"kent",
    "lancashire lightning":"lancashire",
    "leicestershire foxes":"leicestershire",
    "middlesex":"middlesex",
    "northamptonshire steelbacks":"northamptonshire",
    "nottinghamshire outlaws":"nottinghamshire",
    "somerset":"somerset",
    "surrey":"surrey",
    "sussex sharks":"sussex",
    "warwickshire bears":"warwickshire",
    "worcestershire rapids":"worcestershire",
    "yorkshire":"yorkshire"
  };
  return aliases[raw] || raw.replace(/ (bears|sharks|outlaws|steelbacks|foxes|falcons|lightning|rapids|hawks|spitfires|lions)$/,"");
}
async function firstAvailableText(paths) {
  for (const path of paths) {
    try { return await getText(path); } catch (error) {}
  }
  return "";
}
function buildFixtureRatingIndex(rows) {
  const latestWeekByTeam = new Map();
  for (const row of rows) {
    if (row.data_status && row.data_status !== "Complete") continue;
    const team = fixtureTeamKey(row.team);
    const week = Number(row.gameweek);
    if (!team || !Number.isFinite(week) || !Number.isFinite(Number(row.rating))) continue;
    latestWeekByTeam.set(team, Math.max(latestWeekByTeam.get(team) || 0, week));
  }
  const bestByTeam = new Map();
  for (const row of rows) {
    const team = fixtureTeamKey(row.team);
    if (!team || Number(row.gameweek) !== latestWeekByTeam.get(team) || !Number.isFinite(Number(row.rating))) continue;
    if (row.data_status && row.data_status !== "Complete") continue;
    const current = bestByTeam.get(team);
    if (!current || Number(row.rating) > Number(current.rating)) bestByTeam.set(team, row);
  }
  return bestByTeam;
}
function formatFixtureDate(value) {
  const date = new Date(value + "T12:00:00");
  return date.toLocaleDateString("en-GB", {weekday:"short", day:"numeric", month:"short"});
}
async function openFixturePlayerScorecard(player, fixtureCompetition) {
  if (!player) return;
  const key = fixtureCompetition;
  const season = String(player.season || (key === "county-championship" ? "2026" : "2026"));
  const config = COMPETITIONS[key];
  if (!config) return;
  const cacheKey = key + "|" + season;
  try {
    if (!fixtureScorecardDetailsCache.has(cacheKey)) {
      fixtureScorecardDetailsCache.set(cacheKey, getJson(config.details(season)));
    }
    const details = await fixtureScorecardDetailsCache.get(cacheKey);
    const previous = { competitionKey, competition, gameweekDetails };
    competitionKey = key;
    competition = config;
    gameweekDetails = details || {};
    const role = player.role || "batter";
    openAwardDetails({
      ...player,
      season: Number(season),
      gameweek: Number(player.gameweek),
      status: "Awarded",
      data_status: player.data_status || "Complete",
      stage_label: player.stage_label
    }, role, "Last time out");
    competitionKey = previous.competitionKey;
    competition = previous.competition;
    gameweekDetails = previous.gameweekDetails;
  } catch (error) {
    fixtureScorecardDetailsCache.delete(cacheKey);
    console.error("Could not open fixture player scorecard:", error);
    const content = document.querySelector("#scorecard-content");
    const dialog = document.querySelector("#scorecard-dialog");
    if (content && dialog && typeof dialog.showModal === "function") {
      document.querySelector("#scorecard-title").textContent = player.player + " · Match scorecard";
      document.querySelector("#scorecard-subtitle").textContent = player.team || "Player";
      content.replaceChildren(el("p","empty-cell","The match scorecard is not available for this player yet."));
      dialog.showModal();
    }
  }
}

function fixtureCompetitionLabel(key) {
  return key === "county-championship" ? "COUNTY CHAMPIONSHIP" : key === "t20-blast" ? "T20 BLAST" : "ONE DAY CUP";
}
function renderFixtureTicker() {
  const track = document.querySelector("#fixture-ticker-track");
  if (!track) return;
  const today = new Date();
  const upcoming = fixtureRows.filter(fixture => new Date(fixture.date + "T23:59:59") >= today)
    .sort((a,b) => a.date.localeCompare(b.date) || a.competition.localeCompare(b.competition) || a.home.localeCompare(b.home));
  const pageSize = 6;
  const pageCount = Math.max(1, Math.ceil(upcoming.length / pageSize));
  let page = 0;
  const heading = document.querySelector("#fixture-ticker-competition");
  const previous = document.querySelector("#fixtures-prev");
  const next = document.querySelector("#fixtures-next");
  const pageLabel = document.querySelector("#fixtures-page");
  const renderPage = () => {
    const visible = upcoming.slice(page * pageSize, (page + 1) * pageSize);
    track.replaceChildren();
    if (!visible.length) {
      track.append(el("p","fixture-ticker-empty","The next season's fixtures will appear here once published."));
      heading.textContent = "FIXTURES TO BE CONFIRMED";
    } else {
      heading.textContent = fixtureCompetitionLabel(visible[0].competition);
      for (const fixture of visible) {
        const card = el("article", "fixture-card fixture-card--" + fixture.competition);
        const competitionName = el("span","fixture-card-competition",fixtureCompetitionLabel(fixture.competition));
        const date = el("span","fixture-card-date",formatFixtureDate(fixture.date) + " · " + (fixture.time || "TIME TBC"));
        const teams = el("div","fixture-card-teams");
        const homeRow = el("div","fixture-card-team-row");
        homeRow.append(el("strong","fixture-card-team-name",fixture.home),el("span","fixture-card-vs","v"));
        const awayRow = el("div","fixture-card-team-row");
        awayRow.append(el("strong","fixture-card-team-name",fixture.away));
        teams.append(homeRow,awayRow);
        const venue = el("p","fixture-card-venue",fixture.venue || "Ground TBC");
        const watch = el("div","fixture-card-watch");
        watch.append(el("span","fixture-watch-label","ONES TO WATCH"));
        const ratings = fixtureRatingsByCompetition[fixture.competition] || new Map();
        const homePlayer = ratings.get(fixtureTeamKey(fixture.home));
        const awayPlayer = ratings.get(fixtureTeamKey(fixture.away));
        const watchRow = el("div","fixture-watch-players");
        const makeWatchPlayer = (player, teamName) => {
          const item = el("div","fixture-watch-player");
          if (!player) {
            item.append(
              el("span","fixture-watch-player-name","To be confirmed"),
              el("span","fixture-watch-player-club",teamName)
            );
            return item;
          }
          const playerInfo = el("div","fixture-watch-player-info");
          const playerButton = el("button","fixture-watch-player-name fixture-watch-player-trigger",player.player);
          playerButton.type = "button";
          playerButton.addEventListener("click",() => openFixturePlayerScorecard(player,fixture.competition));
          playerInfo.append(
            playerButton,
            el("span","fixture-watch-player-club",player.team || teamName)
          );
          const recentScore = el("button","fixture-watch-player-score fixture-watch-player-trigger",Number(player.rating).toFixed(1));
          recentScore.type = "button";
          recentScore.setAttribute("aria-label","Open " + player.player + "'s match scorecard · rating " + Number(player.rating).toFixed(1));
          recentScore.addEventListener("click",() => openFixturePlayerScorecard(player,fixture.competition));
          item.append(playerInfo,recentScore);
          return item;
        };
        watchRow.append(makeWatchPlayer(homePlayer,fixture.home),makeWatchPlayer(awayPlayer,fixture.away));
        watch.append(watchRow);
        card.append(competitionName,date,teams,venue,watch);
        track.append(card);
      }
    }
    previous.disabled = page === 0;
    next.disabled = page >= pageCount - 1;
    pageLabel.textContent = (page + 1) + " / " + pageCount;
  };
  previous.onclick = () => { if (page > 0) { page--; renderPage(); } };
  next.onclick = () => { if (page < pageCount - 1) { page++; renderPage(); } };
  renderPage();
}
async function initFixtureTicker() {
  const track = document.querySelector("#fixture-ticker-track");
  if (!track) return;
  try {
    const fixtureData = await getJson("data/fixtures-2027.json");
    fixtureRows = Array.isArray(fixtureData.fixtures) ? fixtureData.fixtures : [];
    const entries = await Promise.all(Object.entries(FIXTURE_RATING_SOURCES).map(async ([key,paths]) => {
      const csv = await firstAvailableText(paths);
      return [key, buildFixtureRatingIndex(parseCsv(csv))];
    }));
    fixtureRatingsByCompetition = Object.fromEntries(entries);
    renderFixtureTicker();
  } catch (error) {
    track.replaceChildren(el("p","fixture-ticker-empty","Upcoming fixtures are temporarily unavailable."));
    console.error("Fixture ticker:",error);
  }
}

async function loadSeason() {
  const season = document.querySelector("#season-select").value;
  const root = competition.root(season);
  awards = [];
  gameweekDetails = {};
  setStatus(`Loading ${season} data`);
  try {
    const [seasonJson, playersJson, awardsCsv, detailsJson, achievementsJson, weeklyRatingsCsv, groundJson] = await Promise.all([
      getJson(`${root}/season.json`), getJson(`${root}/players.json`),
      getText(typeof competition.awards === "function" ? competition.awards(season) : competition.awards), getJson(typeof competition.details === "function" ? competition.details(season) : competition.details),
      getJson(`${root}/achievements.json`).catch(() => []),
      competitionKey === "county-championship" && season === "2026"
        ? getText("data/weekly-ratings.csv").catch(() => "")
        : getText(`${root}/ratings.csv`).catch(() => ""),
      competitionKey === "county-championship"
        ? getJson(`data/analysis/county-championship/${season}/ground-summary.json`).catch(() => null)
        : Promise.resolve(null)
    ]);
    awards = parseCsv(awardsCsv);
    groundSummary = groundJson || null;
    renderDeckCheck(groundSummary, season);
    weeklyRatings = parseCsv(weeklyRatingsCsv);
    gameweekDetails = detailsJson || {};
    seasonData = seasonJson;
    playerIndex = playersJson;
    // The season leaderboard rows do not carry division metadata. Join it
    // from the player index so the division controls can filter every view.
    const playerDivisions = new Map(
      playerIndex.map(player => [`${player.player_id}|${player.team}`, player.division])
    );
    for (const row of weeklyRatings) {
      row.division = playerDivisions.get(`${row.player_id}|${row.team}`) || null;
    }
    for (const row of [...(seasonData.overall || []), ...(seasonData.overall_all || [])]) {
      row.division = playerDivisions.get(`${row.player_id}|${row.team}`) || null;
    }
    achievementIndex = new Map((achievementsJson || []).map(item => [`${item.player_id}|${item.team}`, item]));
    const disclaimer = document.querySelector("#season-disclaimer");
    if (disclaimer) disclaimer.hidden = competitionKey !== "county-championship" || season !== "2026";
    const types = new Map((seasonData.overall || []).map(row => [`${row.player_id}|${row.team}`, row.player_type]));
    playerIndex.forEach(row => { row.player_type = types.get(`${row.player_id}|${row.team}`) || "player"; });
    renderLeaderboard(seasonData);
    renderAwards(awards);
    if (seasonData.status === "Provisional") {
      setStatus(`${season} season data is provisional · ${seasonData.matches.complete}/${seasonData.matches.scheduled} fixtures complete`, true);
      document.querySelector("#leaderboard-note").textContent = showIneligible
        ? "Provisional rankings. Players below the 75% appearance threshold are included and highlighted; positions are recalculated across the full list."
        : "Provisional rankings: incomplete fixtures are excluded and scores may change when data is updated.";
    } else {
      setStatus(`${season} season data complete`);
      document.querySelector("#leaderboard-note").textContent = showIneligible
        ? "Players below the 75% appearance threshold are included and highlighted; positions are recalculated across the full list."
        : "Rankings use the published scoring and eligibility rules.";
    }
    renderSearch(document.querySelector("#player-query").value);
  } catch (error) {
    seasonData = null;
    groundSummary = null;
    renderDeckCheck(null, season);
    playerIndex = [];
    weeklyRatings = [];
    achievementIndex = new Map();
    const disclaimer = document.querySelector("#season-disclaimer");
    if (disclaimer) disclaimer.hidden = competitionKey !== "county-championship" || season !== "2026";
    renderLeaderboard(null);
    renderAwards(awards);
    setStatus(`${season} data is not published yet`, true);
    document.querySelector("#leaderboard-note").textContent = "The selected season's data has not been published yet.";
    renderSearch(document.querySelector("#player-query").value);
    console.error(error);
  }
}
function syncCompetitionLinks() {
  const season = document.querySelector("#season-select").value;
  document.querySelectorAll("[data-competition]").forEach(link => {
    const params = new URLSearchParams({ competition: link.dataset.competition, season });
    link.href = "?" + params.toString();
  });
}
function syncSeasonInUrl() {
  const params = new URLSearchParams(window.location.search);
  params.set("season", document.querySelector("#season-select").value);
  if (competitionKey !== "county-championship") params.set("competition", competitionKey);
  else params.delete("competition");
  const query = params.toString();
  window.history.replaceState({}, "", window.location.pathname + (query ? "?" + query : "") + window.location.hash);
  syncCompetitionLinks();
}
async function init() {
  const seasonSelect = document.querySelector("#season-select");
  seasonSelect.value = VALID_SEASONS.has(requestedSeason) ? requestedSeason : "2026";
  document.body.dataset.competition = competitionKey;
  document.title = "Go Well | " + competition.name;
  const brandTitle = document.querySelector("#brand-title");
  if (brandTitle) brandTitle.textContent = "Go Well";
  const introEyebrow = document.querySelector("#competition-eyebrow");
  if (introEyebrow) introEyebrow.textContent = competition.name.toUpperCase() + " · PLAYER PERFORMANCE";
  const methodologyLink = document.querySelector("#methodology-link");
  if (methodologyLink) methodologyLink.href = "how-it-works.html?competition=" + competitionKey;
  const footerTitle = document.querySelector("#footer-competition");
  if (footerTitle) footerTitle.textContent = competition.name.toUpperCase() + " · PLAYER RATINGS";
  document.querySelectorAll("[data-competition]").forEach(link => {
    const selected = link.dataset.competition === competitionKey;
    link.classList.toggle("active", selected);
    link.setAttribute("aria-current", selected ? "page" : "false");
  });
  syncCompetitionLinks();
  initFixtureTicker();
  const playerDialog = document.querySelector("#player-dialog");
  document.querySelector("#player-close").addEventListener("click", () => playerDialog.close());
  playerDialog.addEventListener("click", event => {
    if (event.target === playerDialog) playerDialog.close();
  });
  const scorecardDialog = document.querySelector("#scorecard-dialog");
  document.querySelector("#scorecard-close").addEventListener("click", () => scorecardDialog.close());
  scorecardDialog.addEventListener("click", event => {
    if (event.target === scorecardDialog) scorecardDialog.close();
  });
  await loadSeason();
  document.querySelector("#season-select").addEventListener("change", () => {
    syncSeasonInUrl();
    showIneligible = false;
    const toggle = document.querySelector("#toggle-ineligible");
    if (toggle) { toggle.textContent = "Show players below 75%"; toggle.setAttribute("aria-pressed", "false"); }
    loadSeason();
  });
  document.querySelectorAll("[data-division]").forEach(button => button.addEventListener("click", () => {
    divisionFilter = button.dataset.division;
    document.querySelectorAll("[data-division]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    renderLeaderboard(seasonData);
  }));
  document.querySelectorAll(".view-button").forEach(button => button.addEventListener("click", () => {
    leaderboardView = button.dataset.view;
    document.querySelectorAll(".view-button").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    renderLeaderboard(seasonData);
    document.querySelector("#leaderboard-note").textContent = leaderboardView === "overall"
      ? (showIneligible ? "Players below the 75% appearance threshold are included and highlighted; positions are recalculated across the full list." : "Rankings use the published eligibility and scoring rules.")
      : `Ranked by ${leaderboardView === "batters" ? "batting" : "bowling"} rating. All-rounders are included where they have a qualifying ${leaderboardView === "batters" ? "batting" : "bowling"} record. Movement is not shown for discipline-only rankings.`;
  }));
  const toggle = document.querySelector("#toggle-ineligible");
  if (toggle) toggle.addEventListener("click", () => {
    showIneligible = !showIneligible;
    toggle.textContent = showIneligible ? "Hide players below 75%" : "Show players below 75%";
    toggle.setAttribute("aria-pressed", String(showIneligible));
    renderLeaderboard(seasonData);
    document.querySelector("#leaderboard-note").textContent = showIneligible
      ? "Players below the 75% appearance threshold are included and highlighted; positions are recalculated across the full list."
      : "Rankings use the published scoring and eligibility rules.";
  });
  document.querySelector("#player-query").addEventListener("input", event => renderSearch(event.target.value));
  document.querySelector("#clear-search").addEventListener("click", () => {
    const input = document.querySelector("#player-query");
    input.value = "";
    renderSearch("");
    input.focus();
  });
}
init();
