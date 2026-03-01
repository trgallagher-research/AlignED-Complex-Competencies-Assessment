/**
 * Complex Competencies Assessment — Comparison Viewer
 *
 * Loads assessment data and renders the side-by-side comparison
 * between expert scoring and two Gemini model assessments.
 * Supports both ETS and PERSUADE datasets.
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
let etsData = null;
let persuadeData = null;
let currentDataset = 'ets';
let currentEssayId = null;


/**
 * Initialise the comparison viewer.
 * Loads both datasets and sets up the UI.
 */
document.addEventListener('DOMContentLoaded', function() {
  loadAllData();
});


/**
 * Load both ETS and PERSUADE assessment data.
 */
function loadAllData() {
  var etsPromise = fetch('../data/assessments.json')
    .then(function(response) {
      if (!response.ok) throw new Error('Could not load assessments.json');
      return response.json();
    });

  var persuadePromise = fetch('../data/persuade_assessments.json')
    .then(function(response) {
      if (!response.ok) throw new Error('Could not load persuade_assessments.json');
      return response.json();
    })
    .catch(function() {
      /* PERSUADE data is optional — site works without it */
      return null;
    });

  Promise.all([etsPromise, persuadePromise])
    .then(function(results) {
      etsData = results[0];
      persuadeData = results[1];
      hideLoading();
      buildDatasetSelector();
      switchDataset('ets');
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
 * Build the dataset selector tabs (ETS / PERSUADE).
 * Inserted before the essay selector.
 */
function buildDatasetSelector() {
  var selectorContainer = document.getElementById('essay-selector');
  if (!selectorContainer) return;

  /* Find or create the dataset toggle container */
  var parent = selectorContainer.closest('.essay-selector');
  if (!parent) return;

  var toggle = document.createElement('div');
  toggle.className = 'dataset-toggle';
  toggle.id = 'dataset-toggle';

  var etsBtn = document.createElement('button');
  etsBtn.className = 'dataset-btn active';
  etsBtn.setAttribute('data-dataset', 'ets');
  etsBtn.innerHTML = '<strong>ETS</strong> <span>GRE Argument (6 essays)</span>';
  etsBtn.addEventListener('click', function() { switchDataset('ets'); });
  toggle.appendChild(etsBtn);

  if (persuadeData) {
    var persuadeBtn = document.createElement('button');
    persuadeBtn.className = 'dataset-btn';
    persuadeBtn.setAttribute('data-dataset', 'persuade');
    persuadeBtn.innerHTML = '<strong>PERSUADE</strong> <span>Student essays (12 essays)</span>';
    persuadeBtn.addEventListener('click', function() { switchDataset('persuade'); });
    toggle.appendChild(persuadeBtn);
  }

  /* Insert before the essay selector heading */
  parent.insertBefore(toggle, parent.firstChild);
}


/**
 * Switch between ETS and PERSUADE datasets.
 *
 * @param {string} dataset - Either 'ets' or 'persuade'.
 */
function switchDataset(dataset) {
  currentDataset = dataset;
  currentEssayId = null;

  /* Update toggle button states */
  document.querySelectorAll('.dataset-btn').forEach(function(btn) {
    btn.classList.toggle('active', btn.getAttribute('data-dataset') === dataset);
  });

  /* Rebuild essay selector for this dataset */
  buildEssaySelector();
  buildSummaryStats();

  /* Auto-select the first essay */
  var data = getActiveData();
  if (data && data.essays && data.essays.length > 0) {
    selectEssay(data.essays[0].id);
  }
}


/**
 * Get the currently active dataset object.
 *
 * @returns {Object} The active assessment data.
 */
function getActiveData() {
  return currentDataset === 'persuade' ? persuadeData : etsData;
}


/**
 * Get the ground truth score for an essay.
 * ETS uses 'ets_score', PERSUADE uses 'human_score'.
 *
 * @param {Object} essay - The essay object.
 * @returns {number} The ground truth score.
 */
function getGroundTruthScore(essay) {
  return essay.ets_score || essay.human_score;
}


/**
 * Build the essay selector buttons, grouped by score level.
 */
function buildEssaySelector() {
  var container = document.getElementById('essay-selector');
  if (!container) return;

  var data = getActiveData();
  if (!data) return;

  container.innerHTML = '';

  /* Sort essays by score descending (6 down to 1) */
  var sorted = data.essays.slice().sort(function(a, b) {
    return getGroundTruthScore(b) - getGroundTruthScore(a);
  });

  sorted.forEach(function(essay) {
    var score = getGroundTruthScore(essay);
    var btn = document.createElement('button');
    btn.className = 'essay-btn';
    btn.setAttribute('data-essay-id', essay.id);

    /* For PERSUADE, show a/b suffix since there are 2 per level */
    var label = 'Score ' + score;
    if (essay.id.match(/_[ab]$/)) {
      label += essay.id.slice(-2).toUpperCase().replace('_', ' ');
    }
    btn.textContent = label;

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
  var data = getActiveData();
  if (!data) return;

  currentEssayId = essayId;

  /* Find the essay data */
  var essay = data.essays.find(function(e) {
    return e.id === essayId;
  });
  if (!essay) return;

  /* Update selector button states */
  document.querySelectorAll('.essay-btn').forEach(function(btn) {
    btn.classList.toggle('active', btn.getAttribute('data-essay-id') === essayId);
  });

  /* Display the essay */
  displayEssay(essay, data);

  /* Display the comparison columns */
  displayComparison(essay, data);
}


/**
 * Display the essay text and prompt.
 *
 * @param {Object} essay - The essay object.
 * @param {Object} data - The active dataset.
 */
function displayEssay(essay, data) {
  var title = document.getElementById('essay-title');
  var prompt = document.getElementById('essay-prompt');
  var promptText = document.getElementById('essay-prompt-text');
  var textContainer = document.getElementById('essay-text-container');
  var essayText = document.getElementById('essay-text');

  var score = getGroundTruthScore(essay);
  var source = currentDataset === 'persuade' ? 'Human' : 'ETS';
  title.textContent = source + ' Score ' + score + ' — ' + SCORE_LABELS[score];

  /* Show the prompt */
  prompt.style.display = 'block';
  if (currentDataset === 'persuade') {
    promptText.textContent = data.metadata.prompt_text;
  } else {
    promptText.textContent = data.metadata.argument_prompt;
  }

  /* Show the essay text */
  textContainer.style.display = 'block';
  essayText.textContent = essay.essay_text;
}


/**
 * Display the three-column comparison (Expert, Frontier, Lightweight).
 *
 * @param {Object} essay - The essay object.
 * @param {Object} data - The active dataset.
 */
function displayComparison(essay, data) {
  var grid = document.getElementById('comparison-grid');
  grid.innerHTML = '';

  /* Column 1: Expert ground truth */
  grid.appendChild(buildExpertColumn(essay));

  /* Column 2 & 3: Model assessments */
  var modelKeys = Object.keys(data.metadata.models);
  modelKeys.forEach(function(modelKey) {
    var assessment = essay.assessments[modelKey];
    if (assessment) {
      grid.appendChild(buildModelColumn(assessment, getGroundTruthScore(essay)));
    }
  });
}


/**
 * Build the expert/ground truth column.
 * For ETS: shows score + rater commentary.
 * For PERSUADE: shows score only (no individual rater commentary available).
 *
 * @param {Object} essay - The essay object.
 * @returns {HTMLElement} The column element.
 */
function buildExpertColumn(essay) {
  var col = document.createElement('div');
  col.className = 'comparison-column ets';

  var score = getGroundTruthScore(essay);
  var isPersuade = currentDataset === 'persuade';

  /* Header */
  var header = document.createElement('div');
  header.className = 'comparison-column-header';
  header.innerHTML =
    '<h4>' + (isPersuade ? 'Human Rater' : 'ETS Expert') + '</h4>' +
    '<span class="tier-label">Ground Truth</span>';
  col.appendChild(header);

  /* Score badge */
  col.appendChild(buildScoreBadge(score));

  /* Commentary (ETS only) or info note (PERSUADE) */
  var commentary = document.createElement('div');
  commentary.className = 'assessment-section';

  if (isPersuade) {
    commentary.innerHTML =
      '<div class="assessment-section-label">Scoring Information</div>' +
      '<p>Scored by trained human raters using the PERSUADE/ASAP 6-point holistic rubric. ' +
      'Individual rater commentary is not available for PERSUADE essays.</p>' +
      '<p style="font-size: 0.85rem; color: var(--text-muted); margin-top: 0.5rem;">' +
      'Word count: ' + (essay.word_count || '—') + '</p>';
  } else {
    commentary.innerHTML =
      '<div class="assessment-section-label">Rater Commentary</div>' +
      '<p>' + escapeHtml(essay.ets_commentary) + '</p>';
  }
  col.appendChild(commentary);

  /* No feedback from expert raters */
  var noFeedback = document.createElement('div');
  noFeedback.className = 'assessment-section';
  noFeedback.innerHTML =
    '<div class="assessment-section-label">Formative Feedback</div>' +
    '<p style="color: var(--text-muted); font-style: italic; font-size: 0.85rem;">' +
    (isPersuade
      ? 'Human raters provide scores only. No formative feedback or next-step tasks are included.'
      : 'ETS provides summative scoring and rater commentary only. No formative feedback or next-step tasks are included.') +
    '</p>';
  col.appendChild(noFeedback);

  return col;
}


/**
 * Build a model assessment column.
 *
 * @param {Object} assessment - The model assessment object.
 * @param {number} groundTruthScore - The expert ground truth score.
 * @returns {HTMLElement} The column element.
 */
function buildModelColumn(assessment, groundTruthScore) {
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
  var diff = Math.abs(modelScore - groundTruthScore);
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
 * Build summary statistics section from the active dataset.
 */
function buildSummaryStats() {
  var data = getActiveData();
  if (!data || !data.summary) return;

  var container = document.getElementById('summary-stats');
  var grid = document.getElementById('stats-grid');
  if (!container || !grid) return;

  container.style.display = 'block';
  grid.innerHTML = '';

  var summary = data.summary;

  /* Dataset label */
  var datasetLabel = currentDataset === 'persuade' ? 'PERSUADE 2.0' : 'ETS';
  addStat(grid, datasetLabel, 'Dataset');

  /* Total cost */
  addStat(grid, '$' + summary.total_cost_usd.toFixed(2), 'Total Cost');

  /* Total API calls */
  addStat(grid, summary.total_api_calls.toString(), 'API Calls');

  /* Per-model stats */
  var modelKeys = Object.keys(summary.per_model);
  modelKeys.forEach(function(key) {
    var model = summary.per_model[key];
    var displayName = data.metadata.models[key].display_name;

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
