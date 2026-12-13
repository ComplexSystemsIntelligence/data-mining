# Interactive practice apps

The fourteen browser-based practice apps of the book. Each is a self-contained HTML page
that needs no installation and no internet connection: in the web book it is embedded in
the chapter, but it can also be opened directly. The parameters are set with sliders and
the result appears immediately, so the behaviour of each method can be understood through
experimentation as well as from the formulas.

| Chapter | App | Open |
|---|---|---|
| 2. Data warehouses | OLAP cube: roll-up, drill-down, slice | [olap-cube](https://complexsystemsintelligence.github.io/data-mining/apps/olap-cube.html) |
| 3. Data preparation | Data cleaning: Hampel filter and imputation | [data-cleaning](https://complexsystemsintelligence.github.io/data-mining/apps/data-cleaning.html) |
| 4. Exploratory analysis | Principal component analysis: rotating the projection direction | [pca-rotation](https://complexsystemsintelligence.github.io/data-mining/apps/pca-rotation.html) |
| 5. Clustering | The k-means algorithm step by step | [kmeans](https://complexsystemsintelligence.github.io/data-mining/apps/kmeans.html) |
| 6. Association rules | Apriori: frequent itemsets and rules | [apriori](https://complexsystemsintelligence.github.io/data-mining/apps/apriori.html) |
| 7. Model evaluation | ROC curve, PR curve and decision threshold | [roc-threshold](https://complexsystemsintelligence.github.io/data-mining/apps/roc-threshold.html) |
| 8. Regression | Polynomial regression and ridge regularisation | [regression](https://complexsystemsintelligence.github.io/data-mining/apps/regression.html) |
| 9. Classification | Growing a decision tree: splits, entropy, Gini index | [decision-tree](https://complexsystemsintelligence.github.io/data-mining/apps/decision-tree.html) |
| 10. Neural networks | Training a neural network in the browser | [neural-network](https://complexsystemsintelligence.github.io/data-mining/apps/neural-network.html) |
| 11. Anomaly detection | Comparing anomaly detectors | [anomaly](https://complexsystemsintelligence.github.io/data-mining/apps/anomaly.html) |
| 12. Time series | Dynamic time warping (DTW) | [dtw](https://complexsystemsintelligence.github.io/data-mining/apps/dtw.html) |
| 13. Text mining | TF-IDF and cosine similarity | [tfidf](https://complexsystemsintelligence.github.io/data-mining/apps/tfidf.html) |
| 14. Customer analytics | Customer lifetime value calculator | [clv](https://complexsystemsintelligence.github.io/data-mining/apps/clv.html) |
| 15. Process analytics | Soft sensor: inputs, model and laboratory results | [soft-sensor](https://complexsystemsintelligence.github.io/data-mining/apps/soft-sensor.html) |

## Structure

The apps use no external libraries: the shared style comes from `common.css` and the
helper functions (random number generator, axes, heat map) from `common.js`. A new app can
be built on the same pattern and embedded in a chapter with the `{{< app name >}}`
shortcode.
