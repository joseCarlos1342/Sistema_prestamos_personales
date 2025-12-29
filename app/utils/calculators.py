# -*- coding: utf-8 -*-
"""
Calculators Module - Cálculos de negocio centralizados
=====================================================
"""

from typing import Dict, Any, Optional

class FrequencyCalculator:
    """Centraliza todos los cálculos relacionados con frecuencias de pago."""
    
    FREQUENCIES = {
        'mensual': {'days': 30, 'rate_multiplier': 1.0, 'name': 'Mensual'},
        'quincenal': {'days': 15, 'rate_multiplier': 15/30, 'name': 'Quincenal'},
        '20dias': {'days': 20, 'rate_multiplier': 20/30, 'name': 'Cada 20 días'}
    }
    
    @classmethod
    def normalize_frequency(cls, frequency: Optional[str]) -> str:
        if not frequency:
            return 'mensual'
        return frequency.lower().replace(' ', '')
    
    @classmethod
    def get_frequency_config(cls, frequency: Optional[str]) -> Dict[str, Any]:
        normalized = cls.normalize_frequency(frequency)
        return cls.FREQUENCIES.get(normalized, cls.FREQUENCIES['mensual'])
    
    @classmethod
    def adjust_interest_rate(cls, monthly_rate: float, frequency: Optional[str]) -> float:
        config = cls.get_frequency_config(frequency)
        return monthly_rate * config['rate_multiplier']
    
    @classmethod
    def get_frequency_text(cls, frequency: Optional[str]) -> str:
        config = cls.get_frequency_config(frequency)
        return config['name']
