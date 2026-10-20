import numpy as np
import pytest
from sentence_transformers import SentenceTransformer

@pytest.fixture(scope="module")
def embedding_model():
    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

def test_semantic_embedding_dimensions(embedding_model):
    test_text = "Sample research query for dimension verification"
    embedding = embedding_model.encode(test_text, normalize_embeddings=True)
    assert embedding.shape == (384,)
    assert isinstance(embedding, np.ndarray)

def test_semantic_group1_medical_image_classification(embedding_model):
    text_a = "transformer models for medical image classification"
    text_b = "deep learning methods for classifying medical images using transformer architectures"
    text_c = "graph neural networks for molecular prediction"

    embeddings = embedding_model.encode([text_a, text_b, text_c], normalize_embeddings=True)
    sim_ab = float(np.dot(embeddings[0], embeddings[1]))
    sim_ac = float(np.dot(embeddings[0], embeddings[2]))

    # Relative ordering: A and B should be substantially more similar than A and C
    assert sim_ab > sim_ac
    assert sim_ab > 0.6
    assert sim_ac < 0.4

def test_semantic_group2_medical_nlp(embedding_model):
    text_a = "natural language processing for healthcare"
    text_b = "clinical NLP methods for processing medical text"
    text_c = "image segmentation using convolutional neural networks"

    embeddings = embedding_model.encode([text_a, text_b, text_c], normalize_embeddings=True)
    sim_ab = float(np.dot(embeddings[0], embeddings[1]))
    sim_ac = float(np.dot(embeddings[0], embeddings[2]))

    # Relative ordering: A and B should be substantially more similar than A and C
    assert sim_ab > sim_ac
    assert sim_ab > 0.6
    assert sim_ac < 0.4

def test_semantic_group3_graph_neural_networks(embedding_model):
    text_a = "graph neural networks for node classification"
    text_b = "neural message passing methods for graph representation learning"
    text_c = "medical language models for clinical text"

    embeddings = embedding_model.encode([text_a, text_b, text_c], normalize_embeddings=True)
    sim_ab = float(np.dot(embeddings[0], embeddings[1]))
    sim_ac = float(np.dot(embeddings[0], embeddings[2]))

    # Relative ordering: A and B should be substantially more similar than A and C
    assert sim_ab > sim_ac
    assert sim_ab > 0.5
    assert sim_ac < 0.4

def test_semantic_paragraph_retrieval_ranking(embedding_model):
    paragraph = (
        "I am interested in transformer-based approaches for medical image classification, "
        "especially methods that improve classification performance when only a limited amount "
        "of labelled medical data is available."
    )
    candidates = [
        "transformer architectures for classifying medical images",  # Highly relevant
        "deep learning for clinical image analysis",                  # Relevant
        "graph neural networks for molecular prediction",            # Unrelated
        "language models for healthcare text",                       # Partially related domain, different task
    ]

    para_emb = embedding_model.encode([paragraph], normalize_embeddings=True)[0]
    cand_embs = embedding_model.encode(candidates, normalize_embeddings=True)

    sims = [float(np.dot(para_emb, cand_emb)) for cand_emb in cand_embs]

    # Directly matching topic should have highest similarity
    assert sims[0] == max(sims)
    # Related medical imaging should rank above unrelated molecular graph prediction
    assert sims[1] > sims[2]
    # Related medical imaging should rank above NLP for healthcare
    assert sims[0] > sims[3]
