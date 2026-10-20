USE research_paper_system;

-- Insert curated development/test research paper records
INSERT INTO papers (title, authors, abstract, publication_year, venue, doi, url, keywords) VALUES
(
    'Deep Learning for Healthcare Applications: A Comprehensive Survey',
    'John Doe, Jane Smith, Alan Turing',
    'This paper presents a comprehensive review of deep learning architectures applied to clinical decision support, medical imaging, and electronic health record analysis. We evaluate convolutional networks, recurrent models, and attention mechanisms across diverse biomedical datasets.',
    2023,
    'IEEE Transactions on Biomedical Engineering',
    '10.1109/TBME.2023.001',
    'https://example.org/papers/dl-healthcare-survey',
    'deep learning, healthcare, medical imaging, neural networks, clinical decision support'
),
(
    'Natural Language Processing for Medical Text: Clinical Entity Recognition and Relation Extraction',
    'Jane Smith, Emily Chen, Robert Johnson',
    'Electronic Health Records (EHR) contain rich unstructured clinical narratives. In this work, we propose a specialized transformer model fine-tuned on clinical notes to extract medical concepts, diagnoses, and drug interactions with high precision.',
    2024,
    'Journal of Biomedical Informatics',
    '10.1016/j.jbi.2024.002',
    'https://example.org/papers/nlp-medical-text',
    'natural language processing, NLP, medical text, named entity recognition, healthcare, transformers'
),
(
    'Transformer Models for Text Classification: Efficiency and Attention Mechanisms',
    'Alan Turing, Grace Hopper, Claude Shannon',
    'Transformer models have revolutionized natural language processing. This study explores parameter-efficient fine-tuning and sparse attention mechanisms for large-scale document classification tasks, demonstrating reduced compute requirements with minimal accuracy loss.',
    2022,
    'Conference on Empirical Methods in Natural Language Processing (EMNLP)',
    '10.18653/v1/2022.emnlp-main.003',
    'https://example.org/papers/transformers-text-classification',
    'transformers, text classification, natural language processing, attention mechanism, deep learning'
),
(
    'Machine Learning in Clinical Diagnostics: Predictive Modeling for Cardiovascular Disease',
    'Emily Chen, David Wilson, John Doe',
    'Early detection of cardiovascular conditions significantly improves patient outcomes. We develop an ensemble machine learning framework integrating patient vitals, laboratory tests, and demographic factors for 30-day readmission risk prediction.',
    2023,
    'Artificial Intelligence in Medicine',
    '10.1016/j.artmed.2023.004',
    'https://example.org/papers/ml-cardiovascular-diagnostics',
    'machine learning, clinical diagnostics, healthcare, predictive modeling, cardiovascular disease'
),
(
    'Graph Neural Networks for Drug Discovery and Molecular Property Prediction',
    'David Wilson, Robert Johnson, Alan Turing',
    'Drug discovery requires accurate molecular representation learning. We benchmark several graph convolutional networks and message-passing architectures on molecular benchmarks for predicting bioactivity and drug-target interactions.',
    2024,
    'Bioinformatics',
    '10.1093/bioinformatics/btad005',
    'https://example.org/papers/gnn-drug-discovery',
    'graph neural networks, drug discovery, bioinformatics, machine learning, molecular modeling'
),
(
    'Robust Computer Vision for Autonomous Medical Image Segmentation',
    'Grace Hopper, Jane Smith, David Wilson',
    'Automated segmentation of pathological lesions in radiological scans requires robustness against scanner variation. We present a multi-scale U-Net architecture with self-attention gates for high-accuracy MRI and CT organ segmentation.',
    2023,
    'Medical Image Analysis',
    '10.1016/j.media.2023.006',
    'https://example.org/papers/vision-medical-segmentation',
    'computer vision, medical imaging, image segmentation, deep learning, healthcare'
),
(
    'Hybrid Retrieval Architectures for Large-Scale Academic Paper Discovery',
    'Claude Shannon, John Doe, Grace Hopper',
    'Information retrieval in academic domains benefits from combining sparse lexical matching with dense semantic embeddings. We present an empirical comparison of reciprocal rank fusion on multi-million paper scholarly corpora.',
    2024,
    'ACM SIGIR Conference on Research and Development in Information Retrieval',
    '10.1145/3626772.007',
    'https://example.org/papers/hybrid-retrieval-academic',
    'information retrieval, hybrid retrieval, keyword search, semantic search, ranking'
);
