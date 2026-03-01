/**
 * Complex Competencies Assessment — Comparison Viewer
 *
 * Loads assessments.json and renders the side-by-side comparison
 * between ETS expert scoring and two Gemini model assessments.
 */

/* Score level labels for display */
const SCORE_LABELS = {
  6: 'Outstanding',
  5: 'Strong',
  4: 'Adequate',
  3: 'Limited',
  2: 'Seriously Flawed',
  1: 'Fundamentally Deficient'
};

/* Global state */
let assessmentData = null;
let currentEssayId = null;


/**
 * Initialise the comparison viewer.
 * Loads assessments.json and sets up the essay selector buttons.
 */
document.addEventListener('DOMContentLoaded', function() {
  loadAssessmentData();
});


/**
 * Load assessment data from the JSON file.
 * Tries ../data/assessments.json (relative to site/).
 */
function loadAssessmentData() {
  fetch('../data/assessments.json')
    .then(function(response) {
      if (!response.ok) {
        throw new Error('Could not load assessments.json (HTTP ' + response.status + ')');
      }
      return response.json();
    })
    .then(function(data) {
      assessmentData = data;
      hideLoading();
      buildEssaySelector();
      buildSummaryStats();

      /* Auto-select the first essay */
      if (data.essays && data.essays.length > 0) {
        selectEssay(data.essays[0].id);
      }
    })
    .catch(function(error) {
      showError(
        'Assessment data not yet available. Run the evaluation script first: ' +
        'cd eval && python run_assessment.py'
      );
      console.error('Failed to load assessment data:', error);
    });
}


/**
 * Build the essay selector buttons, grouped by score level.
 */
function buildEssaySelector() {
  var container = document.getElementById('essay-selector');
  if (!container || !assessmentData) return;

  container.innerHTML = '';

  /* Sort essays by ETS score descending (6 down to 1) */
  var sorted = assessmentData.essays.slice().sort(function(a, b) {
    return b.ets_score - a.ets_score;
  });

  sorted.forEach(function(essay) {
    var btn = document.createElement('button');
    btn.className = 'essay-btn';
    btn.setAttribute('data-essay-id', essay.id);
    btn.textContent = 'Score ' + essay.ets_score;
    btn.addEventListener('click', function() {
      selectEssay(essay.id);
    });
    container.appendChild(btn);
  });
}


/**
 * Select and display a specific essay with its assessments.
 *
 * @param {string} essayId - The essay ID to display.
 */
function selectEssay(essayId) {
  if (!assessmentData) return;

  currentEssayId = essayId;

  /* Find the essay data */
  var essay = assessmentData.essays.find(function(e) {
    return e.id === essayId;
  });
  if (!essay) return;

  /* Update selector button states */
  document.querySelectorAll('.essay-btn').forEach(function(btn) {
    btn.classList.toggle('active', btn.getAttribute('data-essay-id') === essayId);
  });

  /* Display the essay */
  displayEssay(essay);

  /* Display the comparison columns */
  displayComparison(essay);
}


/**
 * Display the essay text and prompt.
 *
 * @param {Object} essay - The essay object from assessments.json.
 */
function displayEssay(essay) {
  var title = document.getElementById('essay-title');
  var prompt = document.getElementById('essay-prompt');
  var promptText = document.getElementById('essay-prompt-text');
  var textContainer = document.getElementById('essay-text-container');
  var essayText = document.getElementById('essay-text');

  title.textContent = 'ETS Score ' + essay.ets_score + ' — ' + SCORE_LABELS[essay.ets_score];

  /* Show the argument prompt */
  prompt.style.display = 'block';
  promptText.textContent = assessmentData.metadata.argument_prompt;

  /* Show the essay text */
  textContainer.style.display = 'block';
  essayText.textContent = essay.essay_text;
}


/**
 * Display the three-column comparison (ETS, Frontier, Lightweight).
 *
 * @param {Object} essay - The essay object from assessments.json.
 */
function displayComparison(essay) {
  var grid = document.getElementById('comparison-grid');
  grid.innerHTML = '';

  /* Column 1: ETS Expert */
  grid.appendChild(buildETSColumn(essay));

  /* Column 2 & 3: Model assessments */
  var modelKeys = Object.keys(assessmentData.metadata.models);
  modelKeys.forEach(function(modelKey) {
    var assessment = essay.assessments[modelKey];
    if (assessment) {
      grid.appendChild(buildModelColumn(assessment, essay.ets_score));
    }
  });
}


/**
 * Build the ETS expert column.
 *
 * @param {Object} essay - The essay object.
 * @returns {HTMLElement} The column element.
 */
function buildETSColumn(essay) {
  var col = document.createElement('div');
  col.className = 'comparison-column ets';

  /* Header */
  var header = document.createElement('div');
  header.className = 'comparison-column-header';
  header.innerHTML =
    '<h4>ETS Expert</h4>' +
    '<span class="tier-label">Ground Truth</span>';
  col.appendChild(header);

  /* Score badge */
  col.appendChild(buildScoreBadge(essay.ets_score));

  /* Rater commentary */
  var commentary = document.createElement('div');
  commentary.className = 'assessment-section';
  commentary.innerHTML =
    '<div class="assessment-section-label">Rater Commentary</div>' +
    '<p>' + escapeHtml(essay.ets_commentary) + '</p>';
  col.appendChild(commentary);

  /* No feedback or next step from ETS */
  var noFeedback = document.createElement('div');
  noFeedback.className = 'assessment-section';
  noFeedback.innerHTML =
    '<div class="assessment-section-label">Formative Feedback</div>' +
    '<p style="color: var(--text-muted); font-style: italic; font-size: 0.85rem;">' +
    'ETS provides summative scoring and rater commentary only. ' +
    'No formative feedback or next-step tasks are included.' +
    '</p>';
  col.appendChild(noFeedback);

  return col;
}


/**
 * Build a model assessment column.
 *
 * @param {Object} assessment - The model assessment object.
 * @param {number} etsScore - The ETS ground truth score.
 * @returns {HTMLElement} The column element.
 */
function buildModelColumn(assessment, etsScore) {
  var tierClass = assessment.model_tier === 'frontier' ? 'frontier' : 'lightweight';
  var col = document.createElement('div');
  col.className = 'comparison-column ' + tierClass;

  /* Header */
  var header = document.createElement('div');
  header.className = 'comparison-column-header';
  header.innerHTML =
    '<h4>' + escapeHtml(assessment.model_display_name) + '</h4>' +
    '<span class="tier-label">' + escapeHtml(assessment.model_tier) + '</span>';
  col.appendChild(header);

  /* Score badge + match indicator */
  var modelScore = assessment.scoring.score;
  var scoreBadge = buildScoreBadge(modelScore);

  /* Add match indicator */
  var matchSpan = document.createElement('span');
  matchSpan.className = 'score-match';
  var diff = Math.abs(modelScore - etsScore);
  if (diff === 0) {
    matchSpan.classList.add('exact');
    matchSpan.textContent = 'Exact match';
  } else if (diff === 1) {
    matchSpan.classList.add('close');
    matchSpan.textContent = 'Within 1';
  } else {
    matchSpan.classList.add('off');
    matchSpan.textContent = 'Off by ' + diff;
  }
  scoreBadge.appendChild(matchSpan);
  col.appendChild(scoreBadge);

  /* Justification */
  var justification = document.createElement('div');
  justification.className = 'assessment-section';
  justification.innerHTML =
    '<div class="assessment-section-label">Score Justification</div>' +
    '<p>' + escapeHtml(assessment.scoring.justification) + '</p>';
  col.appendChild(justification);

  /* Strengths */
  if (assessment.feedback && assessment.feedback.strengths) {
    var strengths = document.createElement('div');
    strengths.className = 'assessment-section';
    var strengthsHtml = '<div class="assessment-section-label">Strengths</div><ul>';
    assessment.feedback.strengths.forEach(function(s) {
      strengthsHtml += '<li>' + escapeHtml(s) + '</li>';
    });
    strengthsHtml += '</ul>';
    strengths.innerHTML = strengthsHtml;
    col.appendChild(strengths);
  }

  /* Areas for improvement */
  if (assessment.feedback && assessment.feedback.areas_for_improvement) {
    var areas = document.createElement('div');
    areas.className = 'assessment-section';
    var areasHtml = '<div class="assessment-section-label">Areas for Improvement</div><ul>';
    assessment.feedback.areas_for_improvement.forEach(function(a) {
      areasHtml += '<li>' + escapeHtml(a) + '</li>';
    });
    areasHtml += '</ul>';
    areas.innerHTML = areasHtml;
    col.appendChild(areas);
  }

  /* Next step */
  if (assessment.next_step) {
    var nextStep = document.createElement('div');
    nextStep.className = 'assessment-section';
    nextStep.innerHTML =
      '<div class="assessment-section-label">Next Step Task</div>' +
      '<div class="next-step-card">' +
      '<h5>' + escapeHtml(assessment.next_step.task_title) + '</h5>' +
      '<p>' + escapeHtml(assessment.next_step.task_description) + '</p>' +
      '<span class="target-skill">Develops: ' +
      escapeHtml(assessment.next_step.target_skill) + '</span>' +
      '</div>';
    col.appendChild(nextStep);
  }

  return col;
}


/**
 * Build a score badge element.
 *
 * @param {number} score - The score value (1-6).
 * @returns {HTMLElement} The score badge element.
 */
function buildScoreBadge(score) {
  var badge = document.createElement('div');
  badge.className = 'score-badge score-' + score;
  badge.innerHTML =
    '<span class="score-number">' + score + '</span>' +
    '<span class="score-label">' + (SCORE_LABELS[score] || '') + '</span>';
  return badge;
}


/**
 * Build summary statistics section from the assessment data.
 */
function buildSummaryStats() {
  if (!assessmentData || !assessmentData.summary) return;

  var container = document.getElementById('summary-stats');
  var grid = document.getElementById('stats-grid');
  if (!container || !grid) return;

  container.style.display = 'block';
  grid.innerHTML = '';

  var summary = assessmentData.summary;

  /* Total cost */
  addStat(grid, '$' + summary.total_cost_usd.toFixed(2), 'Total Cost');

  /* Total API calls */
  addStat(grid, summary.total_api_calls.toString(), 'API Calls');

  /* Per-model stats */
  var modelKeys = Object.keys(summary.per_model);
  modelKeys.forEach(function(key) {
    var model = summary.per_model[key];
    var displayName = assessmentData.metadata.models[key].display_name;

    addStat(
      grid,
      Math.round(model.exact_match_rate * 100) + '%',
      displayName + ' Exact Match'
    );
    addStat(
      grid,
      Math.round(model.within_one_rate * 100) + '%',
      displayName + ' Within 1'
    );
  });
}


/**
 * Add a single stat item to the stats grid.
 *
 * @param {HTMLElement} container - The container to add to.
 * @param {string} value - The stat value to display.
 * @param {string} label - The stat label.
 */
function addStat(container, value, label) {
  var item = document.createElement('div');
  item.className = 'stat-item';
  item.innerHTML =
    '<div class="stat-value">' + escapeHtml(value) + '</div>' +
    '<div class="stat-label">' + escapeHtml(label) + '</div>';
  container.appendChild(item);
}


/**
 * Hide the loading message.
 */
function hideLoading() {
  var el = document.getElementById('loading-message');
  if (el) el.style.display = 'none';
}


/**
 * Show an error message in place of the loading message.
 *
 * @param {string} message - The error message to display.
 */
function showError(message) {
  var el = document.getElementById('loading-message');
  if (el) {
    el.textContent = message;
    el.style.color = 'var(--score-2)';
  }
}


/**
 * Escape HTML special characters to prevent XSS.
 *
 * @param {string} text - The text to escape.
 * @returns {string} The escaped text.
 */
function escapeHtml(text) {
  if (!text) return '';
  var div = document.createElement('div');
  div.appendChild(document.createTextNode(text));
  return div.innerHTML;
}
