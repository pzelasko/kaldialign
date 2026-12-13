#include <random>
#include "kaldi_align.h"

int LevenshteinEditDistance(const std::vector<int> &ref,
                              const std::vector<int> &hyp,
                              const bool sclite_mode,
                              int *ins, int *del, int *sub) {
  int ins_cost, del_cost, sub_cost;
  if (sclite_mode) {
    ins_cost = INS_COST_SCLITE;
    del_cost = DEL_COST_SCLITE;
    sub_cost = SUB_COST_SCLITE;
  } else {
    ins_cost = INS_COST;
    del_cost = DEL_COST;
    sub_cost = SUB_COST;
  }

  // temp sequence to remember error type and stats.
  std::vector<error_stats> e(ref.size()+1);
  std::vector<error_stats> cur_e(ref.size()+1);
  // initialize the first hypothesis aligned to the reference at each
  // position:[hyp_index =0][ref_index]
  for (size_t i =0; i < e.size(); i ++) {
    e[i].ins_num = 0;
    e[i].sub_num = 0;
    e[i].del_num = i;
    e[i].total_num = i;
    e[i].total_cost = i*del_cost;
  }

  // for other alignments
  for (size_t hyp_index = 1; hyp_index <= hyp.size(); hyp_index ++) {
    cur_e[0] = e[0];
    cur_e[0].ins_num++;
    cur_e[0].total_num++;
    cur_e[0].total_cost += ins_cost;
    for (size_t ref_index = 1; ref_index <= ref.size(); ref_index ++) {
      int ins_err = e[ref_index].total_cost + ins_cost;
      int del_err = cur_e[ref_index-1].total_cost + del_cost;
      int sub_err = e[ref_index-1].total_cost;
      if (hyp[hyp_index-1] != ref[ref_index-1])
        sub_err += sub_cost;

      if (sub_err < ins_err && sub_err < del_err) {
        cur_e[ref_index] = e[ref_index-1];
        if (hyp[hyp_index-1] != ref[ref_index-1]) {
          cur_e[ref_index].sub_num++;  // substitution error should be increased
          cur_e[ref_index].total_num++;
        }
        cur_e[ref_index].total_cost = sub_err;
     } else if (del_err < ins_err) {
        cur_e[ref_index] = cur_e[ref_index-1];
        cur_e[ref_index].total_cost = del_err;
        cur_e[ref_index].del_num++;    // deletion number is increased.
        cur_e[ref_index].total_num++;
     } else {
        cur_e[ref_index] = e[ref_index];
        cur_e[ref_index].total_cost = ins_err;
        cur_e[ref_index].ins_num++;    // insertion number is increased.
        cur_e[ref_index].total_num++;
     }
  }
  e = cur_e;  // alternate for the next recursion.
  }
  size_t ref_index = e.size()-1;
  if (ins != nullptr) {
    *ins = e[ref_index].ins_num;
  }
  if (del != nullptr) {
    *del = e[ref_index].del_num;
  }
  if (sub != nullptr) {
    *sub = e[ref_index].sub_num;
  }
  return e[ref_index].total_num;
}


static int LevenshteinAlignmentImpl(
    const std::vector<int> &a,
    const std::vector<int> &b,
    int eps_symbol,
    const bool sclite_mode,
    std::vector<std::pair<int, int> > *output,
    AlignmentEnds *ends) {
  // Check inputs:
  assert(output || ends);
  if (output) {
    for (size_t i = 0; i < a.size(); i++) assert(a[i] != eps_symbol);
    for (size_t i = 0; i < b.size(); i++) assert(b[i] != eps_symbol);
  }
  if (output) output->clear();

  int ins_cost, del_cost, sub_cost;
  if (sclite_mode) {
    ins_cost = INS_COST_SCLITE;
    del_cost = DEL_COST_SCLITE;
    sub_cost = SUB_COST_SCLITE;
  } else {
    ins_cost = INS_COST;
    del_cost = DEL_COST;
    sub_cost = SUB_COST;
  }

  // inthis is very memory-inefficiently implemented using a vector of vectors.
  size_t M = a.size(), N = b.size();
  size_t m, n;
  std::vector<std::vector<int> > e(M+1);
  for (m = 0; m <=M; m++) e[m].resize(N+1);
  for (n = 0; n <= N; n++)
    e[0][n]  = n*ins_cost;
  for (m = 1; m <= M; m++) {
    e[m][0] = e[m-1][0] + del_cost;
    for (n = 1; n <= N; n++) {
      int sub_or_ok = e[m-1][n-1] + (a[m-1] == b[n-1] ? 0 : sub_cost);
      int del = e[m-1][n] + del_cost;  // assumes a == ref, b == hyp.
      int ins = e[m][n-1] + ins_cost;
      e[m][n] = std::min(sub_or_ok, std::min(del, ins));
    }
  }
  // get time-reversed output first: trace back.
  m = M;
  n = N;
  while (m != 0 || n != 0) {
    size_t last_m, last_n;
    if (m == 0) {
      last_m = m;
      last_n = n-1;
    } else if (n == 0) {
      last_m = m-1;
      last_n = n;
    } else {
      int sub_or_ok = e[m-1][n-1] + (a[m-1] == b[n-1] ? 0 : sub_cost);
      int del = e[m-1][n] + del_cost;  // assumes a == ref, b == hyp.
      int ins = e[m][n-1] + ins_cost;
      // choose sub_or_ok if all else equal.
      if (sub_or_ok < std::min(del, ins)) {
        last_m = m-1;
        last_n = n-1;
      } else {
        if (del < ins) {  // choose del over ins if equal.
          last_m = m-1;
          last_n = n;
        } else {
          last_m = m;
          last_n = n-1;
        }
      }
    }
    if (ends) {
      ends->emplace_back(m, n);
      m = last_m;
      n = last_n;
      continue;
    }
    int a_sym, b_sym;
    a_sym = (last_m == m ? eps_symbol : a[last_m]);
    b_sym = (last_n == n ? eps_symbol : b[last_n]);
    output->push_back(std::make_pair(a_sym, b_sym));
    m = last_m;
    n = last_n;
  }
  if (output) ReverseVector(output);
  if (ends) ReverseVector(ends);
  return e[M][N];
}

int LevenshteinAlignment(const std::vector<int> &a,
                          const std::vector<int> &b,
                          int eps_symbol,
                          const bool sclite_mode,
                          std::vector<std::pair<int, int> > *output) {
  return LevenshteinAlignmentImpl(a, b, eps_symbol, sclite_mode, output, nullptr);
}

AlignmentEnds AlignmentEndpoints(const std::vector<int> &a,
                                 const std::vector<int> &b, bool sclite_mode) {
  AlignmentEnds ends;
  LevenshteinAlignmentImpl(a, b, 0, sclite_mode, nullptr, &ends);
  return ends;
}

int LevenshteinEditDistanceCompound(
    const std::vector<std::string> &ref,
    const std::vector<std::string> &hyp,
    const bool sclite_mode,
    int *ins, int *del, int *sub) {

  int ins_cost, del_cost, sub_cost;
  if (sclite_mode) {
    ins_cost = INS_COST_SCLITE;
    del_cost = DEL_COST_SCLITE;
    sub_cost = SUB_COST_SCLITE;
  } else {
    ins_cost = INS_COST;
    del_cost = DEL_COST;
    sub_cost = SUB_COST;
  }

  size_t M = ref.size(), N = hyp.size();

  // Full 2D table (compound transitions access arbitrary previous rows).
  std::vector<std::vector<error_stats>> e(M + 1, std::vector<error_stats>(N + 1));

  // Initialize first column: deleting ref words.
  for (size_t i = 0; i <= M; i++) {
    e[i][0].ins_num = 0;
    e[i][0].sub_num = 0;
    e[i][0].del_num = i;
    e[i][0].total_num = i;
    e[i][0].total_cost = i * del_cost;
  }
  // Initialize first row: inserting hyp words.
  for (size_t j = 0; j <= N; j++) {
    e[0][j].ins_num = j;
    e[0][j].sub_num = 0;
    e[0][j].del_num = 0;
    e[0][j].total_num = j;
    e[0][j].total_cost = j * ins_cost;
  }

  for (size_t i = 1; i <= M; i++) {
    for (size_t j = 1; j <= N; j++) {
      // --- Standard transitions ---
      int sub_err = e[i-1][j-1].total_cost;
      if (ref[i-1] != hyp[j-1])
        sub_err += sub_cost;
      int del_err = e[i-1][j].total_cost + del_cost;
      int ins_err = e[i][j-1].total_cost + ins_cost;

      if (sub_err < ins_err && sub_err < del_err) {
        e[i][j] = e[i-1][j-1];
        if (ref[i-1] != hyp[j-1]) {
          e[i][j].sub_num++;
          e[i][j].total_num++;
        }
        e[i][j].total_cost = sub_err;
      } else if (del_err < ins_err) {
        e[i][j] = e[i-1][j];
        e[i][j].del_num++;
        e[i][j].total_num++;
        e[i][j].total_cost = del_err;
      } else {
        e[i][j] = e[i][j-1];
        e[i][j].ins_num++;
        e[i][j].total_num++;
        e[i][j].total_cost = ins_err;
      }

      // --- Compound: k ref words -> 1 hyp word ---
      {
        std::string merged = ref[i-1];
        for (size_t k = 2; k <= i; k++) {
          merged = ref[i-k] + merged;
          if (merged.size() > hyp[j-1].size()) break;
          if (merged == hyp[j-1]) {
            if (e[i-k][j-1].total_cost < e[i][j].total_cost) {
              e[i][j] = e[i-k][j-1];  // inherit stats, 0 new errors
            }
          }
        }
      }

      // --- Compound: k hyp words -> 1 ref word ---
      {
        std::string merged = hyp[j-1];
        for (size_t k = 2; k <= j; k++) {
          merged = hyp[j-k] + merged;
          if (merged.size() > ref[i-1].size()) break;
          if (merged == ref[i-1]) {
            if (e[i-1][j-k].total_cost < e[i][j].total_cost) {
              e[i][j] = e[i-1][j-k];  // inherit stats, 0 new errors
            }
          }
        }
      }
    }
  }

  if (ins != nullptr) *ins = e[M][N].ins_num;
  if (del != nullptr) *del = e[M][N].del_num;
  if (sub != nullptr) *sub = e[M][N].sub_num;
  return e[M][N].total_num;
}


static int LevenshteinAlignmentCompoundImpl(
    const std::vector<std::string> &a,
    const std::vector<std::string> &b,
    const std::string &eps_symbol,
    const bool sclite_mode,
    std::vector<std::pair<std::string, std::string>> *output,
    AlignmentEnds *ends) {

  assert(output || ends);
  if (output) output->clear();

  int ins_cost, del_cost, sub_cost;
  if (sclite_mode) {
    ins_cost = INS_COST_SCLITE;
    del_cost = DEL_COST_SCLITE;
    sub_cost = SUB_COST_SCLITE;
  } else {
    ins_cost = INS_COST;
    del_cost = DEL_COST;
    sub_cost = SUB_COST;
  }

  size_t M = a.size(), N = b.size();

  // Cost table.
  std::vector<std::vector<int>> e(M + 1, std::vector<int>(N + 1));
  // Backpointer table.
  struct BackPointer {
    size_t prev_m;
    size_t prev_n;
  };
  std::vector<std::vector<BackPointer>> bp(M + 1, std::vector<BackPointer>(N + 1));

  for (size_t n = 0; n <= N; n++)
    e[0][n] = n * ins_cost;
  for (size_t m = 1; m <= M; m++)
    e[m][0] = m * del_cost;
  // backpointers for borders
  for (size_t n = 1; n <= N; n++)
    bp[0][n] = {0, n - 1};
  for (size_t m = 1; m <= M; m++)
    bp[m][0] = {m - 1, 0};

  for (size_t m = 1; m <= M; m++) {
    for (size_t n = 1; n <= N; n++) {
      int sub_or_ok = e[m-1][n-1] + (a[m-1] == b[n-1] ? 0 : sub_cost);
      int del = e[m-1][n] + del_cost;
      int ins = e[m][n-1] + ins_cost;

      // Choose best standard transition (prefer match/sub > del > ins).
      if (sub_or_ok < std::min(del, ins)) {
        e[m][n] = sub_or_ok;
        bp[m][n] = {m - 1, n - 1};
      } else if (del < ins) {
        e[m][n] = del;
        bp[m][n] = {m - 1, n};
      } else {
        e[m][n] = ins;
        bp[m][n] = {m, n - 1};
      }

      // Compound: k ref words -> 1 hyp word.
      {
        std::string merged = a[m-1];
        for (size_t k = 2; k <= m; k++) {
          merged = a[m-k] + merged;
          if (merged.size() > b[n-1].size()) break;
          if (merged == b[n-1]) {
            if (e[m-k][n-1] < e[m][n]) {
              e[m][n] = e[m-k][n-1];
              bp[m][n] = {m - k, n - 1};
            }
          }
        }
      }

      // Compound: k hyp words -> 1 ref word.
      {
        std::string merged = b[n-1];
        for (size_t k = 2; k <= n; k++) {
          merged = b[n-k] + merged;
          if (merged.size() > a[m-1].size()) break;
          if (merged == a[m-1]) {
            if (e[m-1][n-k] < e[m][n]) {
              e[m][n] = e[m-1][n-k];
              bp[m][n] = {m - 1, n - k};
            }
          }
        }
      }
    }
  }

  // Traceback.
  size_t m = M, n = N;
  while (m != 0 || n != 0) {
    size_t pm = bp[m][n].prev_m;
    size_t pn = bp[m][n].prev_n;
    if (ends) {
      ends->emplace_back(m, n);
      m = pm;
      n = pn;
      continue;
    }
    size_t ref_consumed = m - pm;
    size_t hyp_consumed = n - pn;

    if (ref_consumed > 1 && hyp_consumed == 1) {
      // Compound: multiple ref words -> 1 hyp word.
      std::string ref_str;
      for (size_t idx = pm; idx < m; idx++) {
        if (!ref_str.empty()) ref_str += " ";
        ref_str += a[idx];
      }
      output->push_back({ref_str, b[pn]});
    } else if (ref_consumed == 1 && hyp_consumed > 1) {
      // Compound: 1 ref word -> multiple hyp words.
      std::string hyp_str;
      for (size_t idx = pn; idx < n; idx++) {
        if (!hyp_str.empty()) hyp_str += " ";
        hyp_str += b[idx];
      }
      output->push_back({a[pm], hyp_str});
    } else {
      // Standard transition.
      std::string a_sym = (pm == m) ? eps_symbol : a[pm];
      std::string b_sym = (pn == n) ? eps_symbol : b[pn];
      output->push_back({a_sym, b_sym});
    }
    m = pm;
    n = pn;
  }
  if (output) ReverseVector(output);
  if (ends) ReverseVector(ends);
  return e[M][N];
}

int LevenshteinAlignmentCompound(
    const std::vector<std::string> &a,
    const std::vector<std::string> &b,
    const std::string &eps_symbol,
    const bool sclite_mode,
    std::vector<std::pair<std::string, std::string>> *output) {
  return LevenshteinAlignmentCompoundImpl(a, b, eps_symbol, sclite_mode, output, nullptr);
}

AlignmentEnds AlignmentEndpointsCompound(const std::vector<std::string> &a,
                                         const std::vector<std::string> &b,
                                         bool sclite_mode) {
  AlignmentEnds ends;
  LevenshteinAlignmentCompoundImpl(a, b, "", sclite_mode, nullptr, &ends);
  return ends;
}


namespace internal {

    std::vector<std::pair<int, int>> GetEdits(
        const std::vector<std::vector<int>> &refs,
        const std::vector<std::vector<int>> &hyps
    ) {
        std::vector<std::pair<int, int>> ans;
        for (int i = 0; i != refs.size(); ++i) {
            const auto &ref = refs[i];
            const auto dist = LevenshteinEditDistance(ref, hyps[i], false, nullptr, nullptr, nullptr);
            ans.emplace_back(dist, ref.size());
        }
        return ans;
    }

    std::vector<std::pair<int, int>> GetEditsCompound(
        const std::vector<std::vector<std::string>> &refs,
        const std::vector<std::vector<std::string>> &hyps
    ) {
        std::vector<std::pair<int, int>> ans;
        for (size_t i = 0; i != refs.size(); ++i) {
            const auto &ref = refs[i];
            const auto dist = LevenshteinEditDistanceCompound(
                ref, hyps[i], false, nullptr, nullptr, nullptr);
            ans.emplace_back(dist, static_cast<int>(ref.size()));
        }
        return ans;
    }

    std::pair<double, double> GetBootstrapWerInterval(
        const std::vector<std::pair<int, int>> &edit_sym_per_hyp,
        const int replications,
        const unsigned int seed)
    {
        std::mt19937 rng{seed};
        std::uniform_int_distribution<> dist{0, static_cast<int>(edit_sym_per_hyp.size()) - 1};

        double wer_accum = 0.0, wer_mult_accum = 0.0;
        for (int i = 0; i != replications; ++i) {
            int num_sym = 0, num_errs = 0;
            for (int j = 0; j != edit_sym_per_hyp.size(); ++j) {
                const auto selected = dist(rng);
                const auto &nerr_nsym = edit_sym_per_hyp[selected];
                num_errs += nerr_nsym.first;
                num_sym += nerr_nsym.second;
            }
            const double wer_rep = static_cast<double>(num_errs) / num_sym;
            wer_accum += wer_rep;
            wer_mult_accum += std::pow(wer_rep, 2);
        }

        const double mean = wer_accum / replications;
        const double _tmp = wer_mult_accum / replications - std::pow(mean, 2);
        double interval = 0.0;
        if (_tmp > 0) {
            interval = 1.96 * std::sqrt(_tmp);
        }
        return std::make_pair(mean, interval);
    }

    double GetPImprov(
        const std::vector<std::pair<int, int>> &edit_sym_per_hyp,
        const std::vector<std::pair<int, int>> &edit_sym_per_hyp2,
        const int replications,
        const unsigned int seed
    ) {
        std::mt19937 rng{seed};
        std::uniform_int_distribution<> dist{0, static_cast<int>(edit_sym_per_hyp.size()) - 1};

        double improv_accum = 0.0;
        for (int i = 0; i != replications; ++i) {
            int num_errs = 0;
            for (int j = 0; j != edit_sym_per_hyp.size(); ++j) {
                const auto selected = dist(rng);
                num_errs += edit_sym_per_hyp[selected].first - edit_sym_per_hyp2[selected].first;
            }
            if (num_errs > 0) {
                improv_accum += 1;
            }
        }

        return improv_accum / replications;
    }

}
