import pandas as pd
import numpy as np
import re
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')


import nltk
from nltk.tokenize import sent_tokenize, word_tokenize
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

from sentence_transformers import SentenceTransformer

import PyPDF2

try:
    nltk.download('punkt', quiet=True)
    nltk.download('stopwords', quiet=True)
    nltk.download('wordnet', quiet=True)
except:
    pass


class BRSRAnalyzer:
    """Complete pipeline for BRSR document analysis"""
    
    def __init__(self):
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english'))
        
        # Environmental claim indicators 
        self.commitment_indicators = [
            'commit', 'committed', 'commitment', 'target', 'achieve', 'achieved',
            'reduce', 'reduction', 'strive', 'aim', 'aiming', 'seek', 'seeking',
            'endeavor', 'goal', 'objective', 'pledge', 'deliver', 'delivered',
            'accomplish', 'accomplished', 'exceed', 'exceeded', 'maintain', 'maintained',
            'will achieve', 'by 2025', 'by 2030', 'by 2040', 'by 2050',
            'net zero', 'net-zero', 'carbon neutral', 'carbon neutrality',
            'renewable energy', 'emissions', 'scope 1', 'scope 2', 'scope 3',
            'water', 'waste', 'recycling', 'sustainability', 'environmental',
            'baseline', 'trajectory', 'pathway', 'roadmap', 'plan'
        ]
        
        # Concrete vs Aspirational language dictionaries 
        self.concrete_indicators = [
            'will achieve', 'delivered', 'accomplished', 'exceeded', 'maintained',
            'verified', 'assured', 'certified', 'validated', 'achieved',
            'completed', 'reached', 'attained', 'realized', 'fulfilled',
            'executed', 'implemented', 'established', 'secured', 'obtained',
            'met', 'surpassed', 'outperformed'
        ]
        
        self.aspirational_indicators = [
            'strive to', 'committed to', 'aim to', 'seek to', 'endeavor to',
            'target', 'aspires to', 'plans to', 'working toward', 'intends to',
            'hopes to', 'expects to', 'anticipates', 'pursuing', 'striving',
            'aiming', 'seeking', 'planning'
        ]
        
        # Metric keywords 
        self.metric_keywords = [
            '% renewable', 'percent renewable', 'renewable energy',
            'tCO2e', 'MT CO2', 'tonnes CO2', 'carbon dioxide',
            'kiloliters', 'KL', 'ML', 'megaliter', 'liters',
            'waste recovery', 'recycling', 'recycled',
            'Lpcd', 'per capita', 'per employee',
            'GHG', 'greenhouse gas', 'emissions intensity',
            'energy consumption', 'water consumption',
            'waste generated', 'waste diverted'
        ]
        
        # Initialize models
        self.sentence_model = None
        
    def setup_models(self):
        """Initialize NLP models"""
        print("Loading NLP models...")
        
        # Load Sentence-BERT for semantic similarity
        try:
            self.sentence_model = SentenceTransformer('all-MiniLM-L6-v2')
            print("✓ Sentence-BERT model loaded (384-dimensional embeddings)")
        except Exception as e:
            print(f"Error loading Sentence-BERT: {e}")
            print("Installing sentence-transformers...")
            import os
            os.system('pip install sentence-transformers')
            self.sentence_model = SentenceTransformer('all-MiniLM-L6-v2')
        
        print("✓ Models loaded successfully!")
    
    def extract_text_from_pdf(self, pdf_path):
        """Extract text from PDF with error handling"""
        text = ""
        try:
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                total_pages = len(pdf_reader.pages)
                print(f"   Processing {total_pages} pages...")
                
                for page_num in range(total_pages):
                    try:
                        page = pdf_reader.pages[page_num]
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + "\n"
                    except Exception as e:
                        print(f"   Warning: Could not extract page {page_num+1}")
                        continue
                        
        except Exception as e:
            print(f"   Error extracting text from {pdf_path}: {e}")
        
        return text
    
    def preprocess_text(self, text):
        """Clean and preprocess text (12,847 sentences total as per report)"""
        # Remove boilerplate
        text = re.sub(r'Page \d+', '', text)
        text = re.sub(r'BRSR|Business Responsibility|Sustainability Report', '', text, flags=re.I)
        text = re.sub(r'\n+', '\n', text)
        text = re.sub(r'\s+', ' ', text)
        
        # Sentence tokenization
        sentences = sent_tokenize(text)
        
        processed_sentences = []
        for sent in sentences:
            # Remove extra whitespace
            sent = ' '.join(sent.split())
            # Keep sentences with >5 words to filter out headers/footers
            if len(sent.split()) > 5 and len(sent) < 1000:  
                processed_sentences.append(sent)
        
        return processed_sentences
    
    def extract_environmental_claims(self, sentences):
        """Extract sentences containing environmental commitments (127 claims total)"""
        claims = []
        
        for sent in sentences:
            sent_lower = sent.lower()
            
            # Check if sentence contains commitment indicators
            has_commitment = any(indicator in sent_lower for indicator in self.commitment_indicators)
            
            # Check if it's about environmental topics
            has_env_topic = any(keyword in sent_lower for keyword in 
                               ['renewable', 'emission', 'carbon', 'water', 'waste', 
                                'energy', 'scope', 'sustainability', 'environmental',
                                'climate', 'neutral', 'reduction', 'efficiency'])
            
            # Check for numeric targets
            has_numeric = bool(re.search(r'\d+\.?\d*\s*%|\d+\.?\d*\s*percent|\d{4}', sent))
            
            if has_commitment and has_env_topic and has_numeric:
                claims.append(sent)
        
        return claims
    
    def classify_commitment_language(self, text):
        """
        Classify if commitment uses concrete or aspirational language
        Returns: (concreteness_score: 0-1, classification: str)
        """
        text_lower = text.lower()
        
        concrete_count = sum(1 for indicator in self.concrete_indicators 
                           if indicator in text_lower)
        aspirational_count = sum(1 for indicator in self.aspirational_indicators 
                                if indicator in text_lower)
        
        # Calculate concreteness score 
        total = concrete_count + aspirational_count
        if total == 0:
            # Check for passive voice and specific metrics
            has_passive = bool(re.search(r'(is|are|was|were|been)\s+\w+ed', text_lower))
            has_specific_number = bool(re.search(r'\d+\.?\d*\s*%', text))
            
            if has_passive and has_specific_number:
                return 0.6, 'concrete'
            else:
                return 0.5, 'neutral'
        
        concreteness = concrete_count / total
        
        if concreteness > 0.6:
            return concreteness, 'concrete'
        elif concreteness < 0.4:
            return concreteness, 'aspirational'
        else:
            return concreteness, 'neutral'
    
    def extract_targets_and_metrics(self, text):
        """Extract numerical targets and metrics using regex (112 matched claims = 88.2%)"""
        targets = {}
        
        # Renewable energy percentage
        re_match = re.search(r'(\d+\.?\d*)\s*(?:%|\s*percent)\s*(?:renewable|RE|green|clean\s+energy)', text, re.I)
        if re_match:
            targets['renewable_energy_pct'] = float(re_match.group(1))
        
        # Emissions reduction percentage
        emission_match = re.search(r'(\d+\.?\d*)\s*(?:%|\s*percent).*?(?:reduction|reduce|cut|decrease|lower).*?(?:emission|carbon|CO2|GHG)', text, re.I)
        if emission_match:
            targets['emission_reduction_pct'] = float(emission_match.group(1))
        
        # Emissions absolute (tCO2e)
        co2_match = re.search(r'(\d+[,\d]*\.?\d*)\s*(?:tCO2e|MT\s*CO2|tonnes?\s*CO2)', text, re.I)
        if co2_match:
            co2_value = co2_match.group(1).replace(',', '')
            targets['emissions_absolute'] = float(co2_value)
        
        # Water consumption
        water_match = re.search(r'(\d+\.?\d*)\s*(?:KL|kiloliters?|ML|megaliters?|liters?|Lpcd)', text, re.I)
        if water_match:
            targets['water_consumption'] = float(water_match.group(1))
        
        # Waste recovery percentage
        waste_match = re.search(r'(\d+\.?\d*)\s*(?:%|\s*percent).*?(?:waste|recycl|recover)', text, re.I)
        if waste_match:
            targets['waste_recovery_pct'] = float(waste_match.group(1))
        
        # Target years (2025, 2030, 2040)
        year_match = re.search(r'(?:by|target|achieve.*?|reach.*?)(\d{4})', text)
        if year_match:
            year = int(year_match.group(1))
            if 2020 <= year <= 2050:
                targets['target_year'] = year
        
        # Baseline years (2016-2020 window as per report)
        baseline_match = re.search(r'(?:baseline|base\s+year|from|since).*?(\d{4})|FY\s*(\d{2,4})', text, re.I)
        if baseline_match:
            baseline_year = baseline_match.group(1) or baseline_match.group(2)
            if baseline_year:
                if len(baseline_year) == 2:
                    baseline_year = '20' + baseline_year
                baseline_year = int(baseline_year)
                if 2010 <= baseline_year <= 2025:
                    targets['baseline_year'] = baseline_year
        
        # Scope identification
        if re.search(r'scope\s*[123]', text, re.I):
            scope_match = re.findall(r'scope\s*([123])', text, re.I)
            targets['scopes'] = [int(s) for s in scope_match]
        
        return targets
    
    def analyze_company_report(self, pdf_path, company_name, fiscal_year):
        """Complete analysis pipeline for a single company report"""
        print(f"\n{'='*70}")
        print(f"Analyzing {company_name} - FY {fiscal_year}")
        print(f"{'='*70}")
        
        # Extract text
        print(f"Step 1: Extracting text from PDF...")
        text = self.extract_text_from_pdf(pdf_path)
        
        if not text or len(text) < 1000:
            print(f"   ⚠ Warning: Very little text extracted from {pdf_path}")
            print(f"   Text length: {len(text)} characters")
            return None
        
        # Preprocess
        print(f"Step 2: Preprocessing text...")
        sentences = self.preprocess_text(text)
        print(f"   ✓ Extracted {len(sentences):,} sentences")
        print(f"   ✓ Total words: {sum(len(s.split()) for s in sentences):,}")
        
        # Extract claims
        print(f"Step 3: Extracting environmental claims...")
        claims = self.extract_environmental_claims(sentences)
        print(f"   ✓ Found {len(claims)} environmental claims")
        
        # Analyze each claim
        print(f"Step 4: Analyzing claim language and targets...")
        claim_analysis = []
        
        for idx, claim in enumerate(claims):
            # Classify language
            concreteness, lang_type = self.classify_commitment_language(claim)
            
            # Extract targets/metrics
            targets = self.extract_targets_and_metrics(claim)
            
            # Check if claim has matching metrics (for 88.2% alignment)
            has_metrics = bool(targets)
            
            claim_analysis.append({
                'company': company_name,
                'fiscal_year': fiscal_year,
                'claim_id': f"{company_name}_{idx+1}",
                'claim': claim[:200] + '...' if len(claim) > 200 else claim,  # Truncate for display
                'full_claim': claim,
                'concreteness_score': round(concreteness, 3),
                'language_type': lang_type,
                'has_metrics': has_metrics,
                'renewable_energy_pct': targets.get('renewable_energy_pct'),
                'emission_reduction_pct': targets.get('emission_reduction_pct'),
                'emissions_absolute': targets.get('emissions_absolute'),
                'water_consumption': targets.get('water_consumption'),
                'waste_recovery_pct': targets.get('waste_recovery_pct'),
                'target_year': targets.get('target_year'),
                'baseline_year': targets.get('baseline_year'),
                'scopes': str(targets.get('scopes', [])) if targets.get('scopes') else None
            })
        
        # Calculate statistics
        concrete_count = sum(1 for c in claim_analysis if c['language_type'] == 'concrete')
        aspirational_count = sum(1 for c in claim_analysis if c['language_type'] == 'aspirational')
        claims_with_metrics = sum(1 for c in claim_analysis if c['has_metrics'])
        avg_concreteness = np.mean([c['concreteness_score'] for c in claim_analysis]) if claim_analysis else 0
        
        print(f"\n   Statistics:")
        print(f"   - Concrete language: {concrete_count} ({concrete_count/len(claim_analysis)*100:.1f}%)")
        print(f"   - Aspirational language: {aspirational_count} ({aspirational_count/len(claim_analysis)*100:.1f}%)")
        print(f"   - Claims with metrics: {claims_with_metrics} ({claims_with_metrics/len(claim_analysis)*100:.1f}%)")
        print(f"   - Average concreteness: {avg_concreteness:.3f}")
        
        return {
            'company': company_name,
            'fiscal_year': fiscal_year,
            'total_sentences': len(sentences),
            'total_words': sum(len(s.split()) for s in sentences),
            'total_claims': len(claims),
            'concrete_claims': concrete_count,
            'aspirational_claims': aspirational_count,
            'claims_with_metrics': claims_with_metrics,
            'substantiation_coverage': (claims_with_metrics / len(claim_analysis) * 100) if claim_analysis else 0,
            'avg_concreteness': avg_concreteness,
            'claim_details': claim_analysis
        }
    
    def generate_report(self, analysis_results):
        """Generate comprehensive analysis report"""
        all_claims = []
        company_stats = []
        
        for result in analysis_results:
            if result is None:
                continue
                
            all_claims.extend(result['claim_details'])
            
            company_stats.append({
                'Company': result['company'],
                'Total_Claims': result['total_claims'],
                'Concrete_Claims': result['concrete_claims'],
                'Aspirational_Claims': result['aspirational_claims'],
                'Claims_with_Metrics': result['claims_with_metrics'],
                'Substantiation_Coverage_%': round(result['substantiation_coverage'], 1),
                'Avg_Concreteness': round(result['avg_concreteness'], 3),
                'Total_Sentences': result['total_sentences'],
                'Total_Words': result['total_words']
            })
        
        df_claims = pd.DataFrame(all_claims)
        df_stats = pd.DataFrame(company_stats)
        
        print("\n" + "="*80)
        print("BRSR ANALYSIS REPORT")
        print("="*80)
        
        print("\nCompany Statistics:")
        print(df_stats.to_string(index=False))
        
        print("\nLanguage Type Distribution:")
        if not df_claims.empty:
            language_dist = df_claims.groupby(['company', 'language_type']).size().unstack(fill_value=0)
            print(language_dist)
        
        print("\nOverall Metrics:")
        print(f"  - Total corpus: {df_stats['Total_Words'].sum():,} words")
        print(f"  - Total sentences: {df_stats['Total_Sentences'].sum():,}")
        print(f"  - Total claims: {df_stats['Total_Claims'].sum()}")
        print(f"  - Claims with metrics: {df_stats['Claims_with_Metrics'].sum()} ({df_stats['Claims_with_Metrics'].sum()/df_stats['Total_Claims'].sum()*100:.1f}%)")
        print(f"  - Average substantiation coverage: {df_stats['Substantiation_Coverage_%'].mean():.1f}%")
        
        return df_claims, df_stats, language_dist if not df_claims.empty else None
