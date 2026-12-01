"""Compare automatic cross-CRM links against labeled synthetic identities."""

from itertools import product

from .normalize import fold, norm_email


def compare_baselines(salesforce, hubspot, truth, result):
    records = {record.uid: record for record in salesforce + hubspot}
    names = {uid: (fold(record.first), fold(record.last)) for uid, record in records.items()}
    emails = {uid: norm_email(record.email) for uid, record in records.items()}
    pairs = list(product((record.uid for record in salesforce), (record.uid for record in hubspot)))
    expected = {pair for pair in pairs if truth[pair[0]] == truth[pair[1]]}
    reviewed = {(d.sf_id, d.hs_id) for d in result.reviews}
    group_for = {uid: group for group in result.review_groups for uid in group}
    linked = {
        "Our engine": {pair for pair in pairs if result.links.get(pair[0])
                       and result.links[pair[0]] == result.links.get(pair[1])},
        "Email only": {pair for pair in pairs if emails[pair[0]] and emails[pair[0]] == emails[pair[1]]},
        "Name only": {pair for pair in pairs if all(names[pair[0]]) and names[pair[0]] == names[pair[1]]},
    }

    def describe(pair, outcome):
        sf, hs = (records[uid] for uid in pair)
        return {
            "salesforce_id": sf.source_id, "hubspot_id": hs.source_id,
            "salesforce_name": f"{sf.first} {sf.last}".strip(),
            "hubspot_name": f"{hs.first} {hs.last}".strip(),
            "outcome": outcome,
        }

    comparisons = []
    for matcher, actual in linked.items():
        missed = []
        for pair in sorted(expected - actual):
            in_group = pair[0] in group_for and group_for[pair[0]] == group_for.get(pair[1])
            pending = matcher == "Our engine" and (pair in reviewed or in_group)
            missed.append(describe(pair, "Pending review" if pending else "No link"))
        comparisons.append({
            "matcher": matcher,
            "incorrect_merges": [describe(pair, "Linked") for pair in sorted(actual - expected)],
            "missed_links": missed,
            "correct_links": len(actual & expected),
        })
    return comparisons
