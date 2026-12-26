"""Future AGI local evaluation with explicit failure reporting."""
def evaluate_result(result):
    if not result['citations']:
        return {'status':'not_applicable','reason':'Agent abstained; no claims to score'}
    try:
        from fi.evals import evaluate
    except Exception as exc:
        return {"status":"error","reason":"Future AGI evaluator unavailable: "+str(exc)}
    context='\n'.join(c['quote'] for c in result['citations'])
    answer=' '.join(c['claim'] for c in result['citations'])
    scores={}
    for metric in ('faithfulness','claim_support'):
        try:
            value=evaluate(metric,output=answer,context=context)
            if value.score is None:raise RuntimeError(getattr(value,'reason',None) or 'No score')
            scores[metric]={'score':float(value.score),'passed':bool(value.passed),'reason':str(getattr(value,'reason',''))}
        except Exception as exc:
            scores[metric]={'error':type(exc).__name__+': '+str(exc)}
    return {'status':'scored' if all('score' in x for x in scores.values()) else 'partial_error','metrics':scores}
